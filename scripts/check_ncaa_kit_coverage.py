"""Inventory exact 2026 uniform texture matches in a packaged game.

This checks whether each disc material resolves in the enabled uniform
group. A native material can be intentional. Presence alone cannot tell
whether a replacement looks right on the player model.
"""
import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from audit_ncaa_assets import Image
from build_ncaa_logo_registry import exact_indexed_source, material_pixels, tiled_art
from check_ncaa_menu_registry import TextureNotFound, lookup
from ncaa_blue_bloods import ROOT, FEATURED_LEGS, pants, resize_material
from ncaa_conferences import season_guide
from ncaa_uniform_sets import uniform_sources


def coverage(iso, pack, library=None):
    with gzip.open(pack, 'rb') as stream:
        if stream.read(8) != b'N11MARK2' or not int.from_bytes(stream.read(4), 'little') & 4:
            raise ValueError('Expected a compact uniform pack')
        table = memoryview(stream.read())
    with (ROOT/'docs/hd/team-logo-roster.csv').open() as stream:
        roster = list(csv.DictReader(stream))
    guide = season_guide()
    schools = {row['id']: row for row in guide if row['kit']}
    power = {row['id'] for row in guide if row['league'] in ('Big Ten', 'Big 12', 'ACC', 'SEC')}
    if len(power) != 67 or power - schools.keys():
        raise ValueError('Incomplete Power Four guide')
    expected = {(team, variant) for team in schools for variant in ('Home', 'Away')}
    expected.update((team, 'Alternate H1') for team, info in schools.items()
                    if info['name'] in ('Ole Miss', 'Louisville'))
    slots = len(expected)
    counts = Counter()
    checked = 0
    unique = set()
    marks = {row['mesh_code']: library / row['source'] for row in roster} if library else {}
    native = {}
    disc = Image(iso)
    with disc.file:
        teams, rows, load, plane, _, _ = uniform_sources(disc, roster)
        if library:
            plain = next(r for r in rows if teams[r['team']] == 'PENNST' and r['variant'] == 'Home')
            blank = plane(load(plain), 'HIPTHIGH', 0).convert('RGB')
        for row in rows:
            team, variant = int(row['team']), row['variant']
            if team not in schools:
                continue
            if variant not in ('Home', 'Away') and not (
                    variant == 'Alternate H1' and schools[team]['name'] in ('Ole Miss', 'Louisville')):
                continue
            expected.remove((team, variant))
            record = load(row)
            code = teams[row['team']]
            verify_legs = library and code in FEATURED_LEGS
            if verify_legs:
                paint = pants(plane(record, 'HIPTHIGH', 0), blank, code, marks[code], variant == 'Home')
            for part in ('TORSOSLEEVE', 'HELMET', 'HIPTHIGH'):
                for level in range(4):
                    image = plane(record, part, level)
                    source = exact_indexed_source(image.tobytes())
                    try:
                        offset, scale = lookup(table, *image.size, source, 4)
                    except TextureNotFound:
                        name = schools[team]['name']
                        native.setdefault(name, {}).setdefault(variant, {}).setdefault(part, []).append(level)
                    else:
                        if not 0 < offset < len(table) or not scale:
                            raise ValueError(f'Invalid replacement for {team} {variant} {part} {level}')
                        if verify_legs and part == 'HIPTHIGH':
                            expected_art = tiled_art(material_pixels(resize_material(paint, image.size)), *image.size)
                            if scale != 1 or table[offset:offset+len(expected_art)] != expected_art:
                                raise ValueError(f'Wrong pants for {code} {variant} level {level}')
                            checked += 1
                            unique.add(hashlib.sha256(image.tobytes()).digest())
                        counts[part] += 1
    if expected:
        raise ValueError(f'Missing uniform slots {sorted(expected)}')
    if library and (checked, len(unique)) != (72, 48):
        raise ValueError('Missing featured pants or unexpected shared source')
    return dict(verified_legs=checked, schools=len(schools), power=len(power), slots=slots, uses=slots*12,
                matched=dict(counts), native=native)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('pack', type=Path)
    parser.add_argument('--verify-legs', type=Path, metavar='LOGO_LIBRARY',
                        help='Compare all nine additional pants sets with the generated pixels')
    parser.add_argument('--require-complete', action='store_true',
                        help='Fail if any guide material still resolves to native artwork')
    args = parser.parse_args()
    report = coverage(args.iso, args.pack, args.verify_legs)
    print(json.dumps(report, indent=2))
    if args.require_complete and (report['native'] or sum(report['matched'].values()) != report['uses']):
        raise SystemExit('Uniform pack has unresolved materials')
