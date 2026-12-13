#!/usr/bin/env python3
"""Compare the published NCAA field-logo textures against the ISO and replacement artwork."""
import argparse
from collections import Counter, defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import struct

from PIL import Image as Raster

from audit_ncaa_assets import Image
from build_ncaa_logo_registry import artwork_pixels, material_pixels, exact_indexed_source, source4, source_colors, tiled_art, wide_field_art
from build_ncaa_stadium_art import field_logo_planes
from check_ncaa_menu_registry import ROOT, TextureNotFound, lookup, menu_entries
from ncaa_uniform_sets import photo_sets
from ncaa_campus import endzone, fan_materials, school_kits, stadium_art
from ncaa_blue_bloods import SCHOOLS, midfield, jerseys
from ncaa_conferences import field_affiliations, field_region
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


def audit(iso, library, pack, exclusions, report, field_season=2010, blue_bloods=False, campus=False):
    with gzip.open(pack, 'rb') as stream:
        version = stream.read(8)
        groups, = struct.unpack('<I', stream.read(4))
        table = memoryview(stream.read())
    if version not in (b'N11MARK1', b'N11MARK2') or not groups & 2:
        raise ValueError('A field-enabled team artwork pack is required')
    menu = {slot: art for slot, _, _, art, _ in menu_entries(library, pack.parent / 'school-marks' if campus else None)}
    teams = read_rows(ROOT / 'docs/hd/team-logo-roster.csv')
    affiliations = field_affiliations(teams) if field_season == 2026 else {}
    schools = {row['mesh_code']: menu[int(row['menu_slot'])]
               for row in teams}
    variant_path = pack.with_name('penn-state.json')
    controls = json.loads(variant_path.read_text()).get('controls') if campus and variant_path.exists() else {}
    photo_slots = {155,156,159,160,348,349} if controls else set()
    roster = set(schools)
    matched_codes = set()
    for row in read_rows(ROOT / 'docs/hd/field-logo-library.csv'):
        schools.setdefault(row['mesh_code'], library / row['library_png'])
    regions = defaultdict(list)
    for row in read_rows(ROOT / 'docs/hd/field-wide-marks.csv'):
        regions[int(row['slot'])].append(field_region(row, affiliations))
    omitted = {(int(r['slot']), int(r['plane']), r['source_sha256']): r['reason']
               for r in read_rows(exclusions) if r['archive'] == 'FLDDATA'}
    counts = Counter()
    def verify(label, source, paint, group, colors=256):
        offset, scale = lookup(table, *source.size, exact_indexed_source(source.tobytes()), group=group)
        expected = material_pixels(paint) if group == 4 or label == "fans" else artwork_pixels(paint, colors)
        if version == b'N11MARK2':
            expected = tiled_art(expected, *paint.size)
        if paint.size != (source.width*scale, source.height*scale) or table[offset:offset+len(expected)] != expected:
            raise ValueError(f'Unexpected replacement for {label}')
        counts[label] += 1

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
            if campus and name.startswith('ez') and name[2:8] in SCHOOLS:
                textures = list(field_logo_planes(decode_method5(raw, size) if compressed else raw))
                paint = endzone(textures, name[2:8])
                for plane, (w, h, pal, pixels) in enumerate(textures):
                    offset, scale = lookup(table, w, h, source4(pixels, pal), group=2)
                    expected = artwork_pixels(paint.resize((w,h), Raster.Resampling.LANCZOS), 16)
                    if version == b'N11MARK2':
                        expected = tiled_art(expected, w, h)
                    if scale != 1 or table[offset:offset+len(expected)] != expected:
                        raise ValueError(f'Wrong end zone for {name}/{plane}')
                    counts['end-zone planes'] += 1
                continue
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
                if blue_bloods and name.startswith('mf') and code in SCHOOLS:
                    paint = midfield(schools[code], code)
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
                        factor = 1 if campus and code not in SCHOOLS else 2
                        level = paint.resize((factor * w, factor * h), Raster.Resampling.LANCZOS)
                        expected = artwork_pixels(level, colors)
                        if version == b'N11MARK2':
                            expected = tiled_art(expected, *level.size)
                        result = ('matched' if scale == factor and table[offset:offset + len(expected)] == expected
                                  else 'wrong pixels')
                out.writerow([slot, name, plane, w, h, result])
                counts[result] += 1
                if result == 'matched':
                    matched_codes.add(code)
        if blue_bloods:
            if field_season != 2026 or not groups & 4:
                raise ValueError('Expected 2026 affiliations and the jersey group')
            for slot, name, level, rgba, paint in jerseys(disc, teams, affiliations, menu, schools):
                if slot in photo_slots:
                    continue
                side = 256 >> level
                offset, scale = lookup(table, side, side, exact_indexed_source(rgba), group=4)
                expected = material_pixels(paint)
                if version == b'N11MARK2':
                    expected = tiled_art(expected, *paint.size)
                if scale != (1 if level else 2) or table[offset:offset + len(expected)] != expected:
                    raise ValueError(f'Jersey mismatch for {name}')
                counts['jersey mips' if level else 'jerseys'] += 1
        if campus:
            for slot, label, level, source, paint in school_kits(disc, teams, affiliations, menu, schools):
                if slot not in photo_slots and not ('lsu' in controls and slot in (210,211,233,234)):
                    verify(label.split()[-1], source, paint, 4)
            if controls:
                for slot, label, level, source, designs, control in photo_sets(disc, teams, schools):
                    verify(label.split()[-1], source, designs[0], 4)
                    if not control:
                        continue
                    offset, scale = lookup(table, *source.size, exact_indexed_source(source.tobytes()), group=4)
                    rows = [row for row in controls[control]['rows'] if row[1]*4 == offset]
                    if not rows or len(rows[0]) != len(designs)+1:
                        raise ValueError('Missing variants for ' + label)
                    for target, design in zip(rows[0][2:], designs[1:]):
                        expected = tiled_art(material_pixels(design), *design.size)
                        if table[target*4:target*4+len(expected)] != expected:
                            raise ValueError('Variant mismatch for ' + label)
                        counts['alternate planes'] += 1
            for slot, level, source, paint in fan_materials(disc):
                verify('fans', source, paint, 2)
            for slot, label, ti, source, paint, mode in stadium_art(disc, schools):
                verify(label.split(' ',1)[1], source, paint, 2)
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
    parser.add_argument('--field-season', type=int, choices=(2010, 2026), default=2010)
    parser.add_argument('--blue-bloods', action='store_true')
    parser.add_argument('--campus', action='store_true')
    audit(**vars(parser.parse_args()))
