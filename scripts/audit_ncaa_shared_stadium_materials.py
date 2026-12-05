#!/usr/bin/env python3
"""Rank stadium textures and indexed patterns by observed venue coverage."""
import argparse
import csv
import hashlib
import re
import struct
from collections import defaultdict
from pathlib import Path

from PIL import Image as Raster, ImageDraw

from build_ncaa_stadium_art import gs_palette, material_texture_pairs, planes
from disc import Image
from ea_madden import decode_method5
from match_ncaa_asset_captures import archive


def audit(iso, output):
    root = output
    root.mkdir(parents=True, exist_ok=True)
    d = Image(iso)
    with d.file:
        _, span, records = archive(d, 'DATA/STADIUMS.DAT')
        counts = defaultdict(set)
        patterns = defaultdict(set)
        pattern_groups = defaultdict(set)
        variant_counts = defaultdict(set)
        representative = {}
        skipped = []
        venues = set()
        all_variants = set()
        primary = re.compile(r'([A-Z0-9]{6})[fns]\.smf')
        for record in records:
            if not record['bytes']:
                continue
            blob = span.read(record['offset'], record['bytes'])
            count = record['decoded_bytes']
            compressed = record['compression'] == 5
            head = decode_method5(blob, count, prefix=min(count, 36)) if compressed else blob
            if head[:4] != b'SMF\0':
                continue
            name = head[8:36].split(b'\0', 1)[0].decode('ascii', errors='replace')
            match = primary.fullmatch(name)
            if not match:
                continue
            code = match[1]
            mesh = decode_method5(blob, count) if compressed else blob
            try:
                bindings = material_texture_pairs(mesh)
                textures, palettes = planes(mesh, 44), planes(mesh, 48)
            except (ValueError, struct.error):
                skipped.append((record['index'], name))
                continue
            venues.add(code)
            all_variants.add(record['index'])
            for ti, pi in sorted(bindings):
                if ti >= len(textures) or pi >= len(palettes):
                    continue
                t, p = textures[ti], palettes[pi]
                w, h, mode, size = struct.unpack_from('<4I', mesh, t)
                if min(w, h) < 16 or mode not in (0, 1) or w * h * (mode + 1) != size * 2:
                    continue
                desc = struct.unpack_from('<4I', mesh, p)
                if desc != (mode, 3, 1024 if mode else 64, 0):
                    continue
                palette = gs_palette(mesh, p) if mode else mesh[p + 16:p + 80]
                raw = mesh[t + 16:t + 16 + size]
                shape = struct.pack('<3I', w, h, mode)
                digest = hashlib.sha256(shape + palette + raw).digest()
                pattern = hashlib.sha256(shape + raw).digest()
                patterns[pattern].add(code)
                pattern_groups[pattern].add(digest)
                counts[digest].add(code)
                variant_counts[digest].add(record['index'])
                representative.setdefault(digest, (record['index'], ti, pi, w, h, mode, palette, raw))
        ranked = sorted(counts, key=lambda k: (-len(counts[k]), -len(variant_counts[k]), k))
        with (root / 'shared.csv').open('w', newline='') as report:
            out = csv.writer(report)
            out.writerow(['sha256', 'venues', 'variants', 'slot', 'texture', 'palette', 'width', 'height', 'bits'])
            for key in ranked:
                slot, ti, pi, w, h, mode, _, _ = representative[key]
                out.writerow([key.hex(), len(counts[key]), len(variant_counts[key]), slot, ti, pi, w, h,
                              8 if mode else 4])
        with (root / 'patterns.csv').open('w', newline='') as report:
            out = csv.writer(report)
            out.writerow(['sha256', 'venues', 'palette_variants', 'slot', 'texture', 'palette', 'width', 'height'])
            for pattern in sorted(patterns, key=lambda k: (-len(patterns[k]), k)):
                matches = pattern_groups[pattern]
                source = max(matches, key=lambda k: (len(counts[k]), k))
                out.writerow([pattern.hex(), len(patterns[pattern]), len(matches), *representative[source][:5]])
        print(f'Audited {len(venues)} venues and {len(all_variants)} primary meshes. '
              f'{len(skipped)} mesh tables could not be parsed.')
        if skipped:
            with (root / 'skipped.csv').open('w', newline='') as report:
                csv.writer(report).writerows([('slot', 'mesh'), *skipped])
        selected = ranked[:60]
        if not selected:
            return
        sheet = Raster.new('RGB', (960, ((len(selected) + 5) // 6) * 108), '#303947')
        pen = ImageDraw.Draw(sheet)
        for i, key in enumerate(selected):
            _, _, _, w, h, mode, pal, raw = representative[key]
            if not mode:
                raw = bytes(j for b in raw for j in (b & 15, b >> 4))
            image = Raster.frombytes('P', (w, h), raw)
            colors = bytearray(pal)
            colors[3::4] = bytes(min(255, 2 * a) for a in colors[3::4])
            image.putpalette(colors, 'RGBA')
            image = image.convert('RGBA')
            image.thumbnail((148, 77))
            x, y = i % 6 * 160, i // 6 * 108
            sheet.paste(image, (x, y), image)
            pen.text((x, y + 80), f'{i + 1} | {len(counts[key])}/{len(venues)} | {w}x{h}', fill='white')
        sheet.save(root / 'shared.png')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('output', type=Path)
    audit(**vars(parser.parse_args()))
