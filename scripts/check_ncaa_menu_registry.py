#!/usr/bin/env python3
"""Check which HD image the packaged texture registry selects for each menu slot."""
import argparse
from collections import Counter
import csv
import gzip
from pathlib import Path
import struct

from PIL import Image as Raster

from ncaa_blue_bloods import SCHOOLS
from audit_ncaa_assets import Image
from build_ncaa_brand_pack import mark_payload
from build_ncaa_event_marks import INVENTORIES, SEASON_BADGES, season_badge
from build_ncaa_logo_registry import menu_pixels, key, source4, source_colors, tiled_art
from ea_madden import decode_method5
from extract_ncaa_menu_background import decode_one_4bit
from match_ncaa_asset_captures import archive

ROOT = Path(__file__).resolve().parents[1]


def menu_entries(library, campus_marks=None):
    with (ROOT / 'docs/hd/team-logo-roster.csv').open(newline='') as stream:
        for row in csv.DictReader(stream):
            source = Path(row['source'])
            art = ROOT / 'assets/hd/custom-marks' / source.name if source.parent == Path('custom') else library / source
            if campus_marks and row['division'] == 'FCS' and source.parent == Path('custom'):
                art = campus_marks / source.name
            yield int(row['menu_slot']), row['school'], row['division'], art, 256
    for inventory in INVENTORIES:
        with inventory.open(newline='') as stream:
            for row in csv.DictReader(stream):
                supplied = row['library']
                art = library / supplied if supplied else ROOT / 'assets/hd/event-marks' / (row['slot'] + '.png')
                yield int(row['slot']), row['headline'], row['kind'], art, 256 if supplied else 16


class TextureNotFound(ValueError):
    pass


def lookup(table, width, height, src, group=1):
    digest = key(width, height, src)
    start, count = struct.unpack_from('<2I', table, 16 + 8 * (digest & 4095))
    for i in range(count):
        tag, dimensions, original, replacement, scale, groups = struct.unpack_from('<6I', table, 4 * (start + 6 * i))
        if tag != digest or dimensions != (width | (height << 16)) or not groups & group:
            continue
        bits, = struct.unpack_from('<I', table, 4 * original)
        if bits not in (4, 8):
            raise ValueError('Invalid source palette size')
        size = 4 + (4 << bits) + width * height * bits // 8
        begin = 4 * original
        if source_colors(table[begin:begin + size].tobytes()) == source_colors(src):
            return replacement * 4, scale
    raise TextureNotFound('No matching texture descriptor')


def audit(iso, library, pack, blue_bloods=False, campus=False):
    with gzip.open(pack, 'rb') as stream:
        version = stream.read(8)
        groups, = struct.unpack('<I', stream.read(4))
        table = memoryview(stream.read())
    if version not in (b'N11MARK1', b'N11MARK2') or not groups & 1:
        raise ValueError('Expected a menu-enabled NCAA artwork pack')
    buckets, entries, pool, words = struct.unpack_from('<4I', table)
    if buckets != 4096 or pool != 4 + 2 * buckets + 6 * entries or len(table) != 4 * (pool + words):
        raise ValueError('Invalid texture registry directory')
    disc = Image(iso)
    seen = set()
    counts = Counter()
    with disc.file:
        _, span, records = archive(disc, 'DATA/UIS_TMLO.DAT')
        with (ROOT / 'docs/hd/team-logo-roster.csv').open(newline='') as stream:
            featured = {int(row['menu_slot']) for row in csv.DictReader(stream) if row['mesh_code'] in SCHOOLS}
        for slot, label, kind, art, colors in menu_entries(library, pack.parent / 'school-marks' if campus else None):
            record = records[slot]
            data = span.read(record['offset'], record['bytes'])
            if record['compression'] == 5:
                data = decode_method5(data, record['decoded_bytes'])
            w, h, _, indices, palette = decode_one_4bit(data)
            try:
                offset, scale = lookup(table, w, h, source4(indices, palette))
            except ValueError as error:
                raise ValueError(f'Slot {slot} ({label}): {error}') from error
            if blue_bloods and slot in SEASON_BADGES:
                image = season_badge(slot)
            elif colors == 16:
                with Raster.open(art) as badge:
                    image = badge.convert('RGBA')
            else:
                _, _, image = mark_payload(data, art)
            factor = 2 if campus and slot not in featured else 4
            if factor == 2:
                image = image.resize((2*w, 2*h), Raster.Resampling.LANCZOS)
            expected = menu_pixels(image, colors, blue_bloods and version == b'N11MARK1')
            if version == b'N11MARK2':
                expected = tiled_art(expected, *image.size)
            if (scale != factor or image.size != (factor * w, factor * h) or
                    table[offset:offset + len(expected)] != expected):
                raise ValueError(f'Slot {slot} ({label}) selects different artwork from {art.name}')
            if slot in seen:
                raise ValueError(f'Duplicate menu slot {slot}')
            seen.add(slot)
            counts[kind] += 1
    print(f'{len(seen)} menu slots matched:', dict(sorted(counts.items())))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('library', type=Path, help='Directory of supplied logo PNGs')
    parser.add_argument('pack', type=Path, help='Packaged team-art.n11gz')
    parser.add_argument('--blue-bloods', action='store_true')
    parser.add_argument('--campus', action='store_true')
    audit(**vars(parser.parse_args()))
