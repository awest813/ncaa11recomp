"""Verify every new source and replacement against the local game and school marks."""
import argparse
import csv
import gzip
from pathlib import Path
from collections import Counter

from audit_ncaa_assets import Image
from build_ncaa_logo_registry import exact_indexed_source, tiled_art, material_pixels
from check_ncaa_menu_registry import TextureNotFound, lookup, menu_entries
from ncaa_blue_bloods import ROOT
from ncaa_conferences import field_affiliations
from ncaa_power import power_sets


def audit(iso, library, pack):
    with gzip.open(pack,'rb') as src:
        if src.read(8) != b'N11MARK2':
            raise ValueError('Expected compact 2026 artwork')
        src.read(4)
        table = memoryview(src.read())
    with (ROOT/'docs/hd/team-logo-roster.csv').open() as stream:
        roster = list(csv.DictReader(stream))
    menu = {slot:art for slot,_,_,art,_ in menu_entries(library,pack.parent/'school-marks')}
    arts = {r['mesh_code']:menu[int(r['menu_slot'])] for r in roster}
    counts = Counter()
    missing = Counter()
    materials = {}
    blobs = set()
    disc = Image(iso)
    with disc.file:
        for slot,label,level,image,paint in power_sets(disc,roster,field_affiliations(roster),menu,arts):
            source = exact_indexed_source(image.tobytes())
            expected = tiled_art(material_pixels(paint,16 if label.endswith(' HIPTHIGH') else 256),*paint.size)
            try:
                offset,scale = lookup(table,*image.size,source,4)
            except TextureNotFound:
                # Count shared equipment once. A shared source cannot safely
                # select different replacements without additional context.
                key = (image.size, source)
                if materials.setdefault(key, expected) != expected:
                    raise ValueError(f'Conflicting material for {slot} {label} level {level}')
                blobs.update((source, expected))
                missing[label.split()[-1], level] += 1
                continue
            if scale!=1 or table[offset:offset+len(expected)]!=expected:
                raise ValueError(f'Wrong artwork for {slot} {label} level {level}')
            counts[label.split()[-1]] += 1
    print('Matched home and road materials including shared sources',dict(counts))
    if missing:
        print('Missing by part and level',dict(missing))
        raise SystemExit(f'{sum(missing.values())} missing materials, {len(materials)} unique sources, '
                         f'{sum(map(len, blobs))} bytes before descriptor overhead')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('iso','library','pack'):
        parser.add_argument(name,type=Path)
    audit(**vars(parser.parse_args()))
