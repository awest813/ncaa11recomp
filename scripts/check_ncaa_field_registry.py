#!/usr/bin/env python3
"""Compare the published NCAA field-logo textures against the ISO and replacement artwork."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
from pathlib import Path
import struct

from PIL import Image as Raster

from audit_ncaa_assets import Image
from build_ncaa_logo_registry import artwork_pixels, source4, source_colors, tiled_art, wide_field_art
from build_ncaa_stadium_art import field_logo_planes
from check_ncaa_menu_registry import ROOT, TextureNotFound, lookup, menu_entries
from ea_madden import decode_method5
from match_ncaa_asset_captures import archive


def read_rows(path):
    with path.open(newline='') as stream:
        return list(csv.DictReader(stream))


def school_mark(path):
    with Raster.open(path) as image:
        mark = image.convert('RGBA')
    mark = mark.crop(mark.getchannel('A').getbbox())
    mark.thumbnail((504, 504), Raster.Resampling.LANCZOS)
    canvas = Raster.new('RGBA', (512, 512))
    canvas.paste(mark, ((512 - mark.width) // 2, (512 - mark.height) // 2))
    return canvas


def audit(iso, library, pack, exclusions, report):
    with gzip.open(pack, 'rb') as stream:
        version = stream.read(8)
        groups, = struct.unpack('<I', stream.read(4))
        table = memoryview(stream.read())
    if version not in (b'N11MARK1', b'N11MARK2') or not groups & 2:
        raise ValueError('A field-enabled team artwork pack is required')
    menu = {slot: art for slot, _, _, art, _ in menu_entries(library)}
    schools = {row['mesh_code']: menu[int(row['menu_slot'])]
               for row in read_rows(ROOT / 'docs/hd/team-logo-roster.csv')}
    roster = set(schools)
    matched_codes = set()
    for row in read_rows(ROOT / 'docs/hd/field-logo-library.csv'):
        schools.setdefault(row['mesh_code'], library / row['library_png'])
    regions = defaultdict(list)
    for row in read_rows(ROOT / 'docs/hd/field-wide-marks.csv'):
        regions[int(row['slot'])].append(row)
    omitted = {(int(r['slot']), int(r['plane']), r['source_sha256']): r['reason']
               for r in read_rows(exclusions) if r['archive'] == 'FLDDATA'}
    counts = Counter()
    disc = Image(iso)
    with disc.file, report.open('w', newline='') as stream:
        out = csv.writer(stream)
        out.writerow(['slot', 'mesh', 'plane', 'width', 'height', 'result'])
        _, span, records = archive(disc, 'DATA/FLDDATA.DAT')
        for record in records:
            if not record['bytes']:
                continue
            slot = record['index']
            raw = span.read(record['offset'], record['bytes'])
            size = record['decoded_bytes']
            compressed = record['compression'] == 5
            head = decode_method5(raw, size, prefix=min(36, size)) if compressed else raw
            if head[:4] != b'SMF\0':
                continue
            name = head[8:36].split(b'\0', 1)[0].decode('ascii')
            code = name[2:-4]
            if name[:2] not in ('mf', 'tf', 'lg'):
                continue
            if code not in schools:
                counts['unmapped mesh'] += 1
                out.writerow([slot, name, '', '', '', 'unmapped mesh'])
                continue
            planes = list(field_logo_planes(decode_method5(raw, size) if compressed else raw))
            if not planes:
                continue
            colors = 16
            if name.startswith('lg'):
                cells = regions[slot]
                if not cells or any(cell['mesh'] != name for cell in cells):
                    raise ValueError(f'Missing field atlas mapping for {slot} {name}')
                paint = wide_field_art(planes[0], cells, schools[code], menu) if cells[0]['source'] else None
                if paint is not None:
                    bounds = tuple(int(cells[0][axis]) for axis in ('left', 'top', 'right', 'bottom'))
                    if len(cells) > 1 or bounds != (0, 0, *planes[0][:2]):
                        colors = 256
            else:
                paint = school_mark(schools[code])
            for plane, (w, h, pal, pixels) in enumerate(planes):
                src = source4(pixels, pal)
                try:
                    offset, scale = lookup(table, w, h, src, group=2)
                except TextureNotFound:
                    digest = hashlib.sha256(b''.join(source_colors(src))).hexdigest()
                    result = 'retained atlas' if paint is None else omitted.get((slot, plane, digest), 'missing')
                else:
                    result = 'unexpected replacement'
                    if paint is not None:
                        level = paint.resize((2 * w, 2 * h), Raster.Resampling.LANCZOS)
                        expected = artwork_pixels(level, colors)
                        if version == b'N11MARK2':
                            expected = tiled_art(expected, *level.size)
                        result = ('matched' if scale == 2 and table[offset:offset + len(expected)] == expected
                                  else 'wrong pixels')
                out.writerow([slot, name, plane, w, h, result])
                counts[result] += 1
                if result == 'matched':
                    matched_codes.add(code)
    print(dict(sorted(counts.items())))
    if roster - matched_codes:
        raise SystemExit(f'Missing field artwork for {sorted(roster - matched_codes)}')
    print(f'All {len(roster)} roster schools matched field artwork.')
    if not counts['matched'] or any(counts[k] for k in ('missing', 'wrong pixels', 'unexpected replacement')):
        raise SystemExit('Field artwork coverage differs from the inventory')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('iso', 'library', 'pack', 'exclusions', 'report'):
        parser.add_argument(name, type=Path)
    audit(**vars(parser.parse_args()))
