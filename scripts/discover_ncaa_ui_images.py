#!/usr/bin/env python3
"""Inventory ISO textures and match supported images to named GS captures."""

import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import struct

from audit_ncaa_assets import Image, Span, terf_records
from audit_ncaa_ui_sources import rgba_image
from ea_madden import decode_method5


def inventory(iso, containers=()):
    image = Image(iso)
    selected = set(containers)
    found = set()
    with image.file:
        for name, layer, sector, size in image.files():
            if selected and name not in selected:
                continue
            if not selected and (not name.startswith('DATA/UIS_') or not name.endswith('.DAT')):
                continue
            span = Span(image.file, sector * 2048, size)
            if span.read(0, min(size, 4)) != b'TERF':
                continue
            found.add(name)
            records, _ = terf_records(span)
            for entry in records:
                method = entry['compression']
                source = span.read(entry['offset'], entry['bytes'])
                row = dict(container=name, layer=layer.index, slot=entry['index'], method=method)
                if not source:
                    yield dict(row, status='empty')
                    continue
                try:
                    if method == 5:
                        source = decode_method5(source, entry['decoded_bytes'])
                    elif method:
                        yield dict(row, status='unhandled-compression')
                        continue
                    row['signature'] = source[:4].hex()
                    if not source.startswith(b'MMAP'):
                        yield dict(row, status='other-resource')
                        continue
                    width, height, pixels = rgba_image(source)
                except (ValueError, struct.error) as error:
                    yield dict(row, status='needs-decoder', detail=str(error))
                    continue
                yield dict(row, status='decoded', size=[width, height],
                           rgba_sha256=hashlib.sha256(pixels).hexdigest())
    if selected - found:
        raise ValueError('No TERF archive found for ' + ', '.join(sorted(selected - found)))


def match(rows, captures):
    layouts = defaultdict(set)
    decoded = defaultdict(list)
    for row in rows:
        if row['status'] != 'decoded':
            continue
        width, height = row['size']
        # GS allocations round up to powers of two.
        layout = (1 << (width - 1).bit_length(), 1 << (height - 1).bit_length())
        layouts[layout].add((width, height))
        decoded[width, height, row['rgba_sha256']].append(row)
        row['matches'] = []
    for screen, directory in captures:
        trace = (directory / 'draws.tsv').read_text()
        for file, draw in re.findall(r'^texture\t(\S+)\tdraw (\d+)$', trace, re.M):
            texture = directory / file
            rgba = texture.with_suffix('.rgba')
            if not rgba.is_file():
                continue
            with texture.open('rb') as header:
                if header.readline().strip() != b'P6':
                    raise ValueError(f'Unexpected capture header in {texture}')
                stride, rows_in_texture = map(int, header.readline().split())
            sizes = layouts.get((stride, rows_in_texture))
            if not sizes:
                continue
            pixels = rgba.read_bytes()
            if len(pixels) != stride * rows_in_texture * 4:
                raise ValueError(f'Unexpected RGBA length in {rgba}')
            for width, height in sizes:
                crop = pixels[:width * height * 4] if width == stride else b''.join(
                    pixels[row * stride * 4:(row * stride + width) * 4] for row in range(height))
                fingerprint = hashlib.sha256(crop).hexdigest()
                for record in decoded.get((width, height, fingerprint), ()):
                    record['matches'].append(dict(screen=screen, capture=rgba.name, draw=int(draw)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('--container', action='append', default=[], help='ISO archive path, e.g. DATA/FLDDATA.DAT')
    parser.add_argument('--capture', action='append', nargs=2, metavar=('SCREEN', 'DIRECTORY'), default=[])
    args = parser.parse_args()
    try:
        rows = list(inventory(args.iso, args.container))
        match(rows, [(screen, Path(directory)) for screen, directory in args.capture])
    except (OSError, ValueError) as error:
        parser.exit(1, str(error) + '\n')
    print(json.dumps(rows, indent=2))
