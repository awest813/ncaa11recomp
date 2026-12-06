#!/usr/bin/env python3
"""Inventory NCAA font atlas dimensions and match their active rows to GS captures."""
import argparse
from collections import defaultdict
import csv
import hashlib
from pathlib import Path
import struct

from audit_ncaa_assets import Image, u32
from audit_ncaa_ui_sources import FONTS, TEAM_FONTS, font_rgba
from match_ncaa_asset_captures import archive


def inventory(iso, captures, output):
    known_rows = {slot: rows for _, slot, _, rows, _, _ in FONTS + TEAM_FONTS}
    by_prefix = defaultdict(list)
    records = []
    disc = Image(iso)
    with disc.file:
        for container in ('FONTS', 'UIS_FONT'):
            _, span, entries = archive(disc, f'DATA/{container}.DAT')
            for entry in entries:
                slot = entry['index']
                data = span.read(entry['offset'], entry['bytes'])
                if container == 'FONTS' and slot == 0:
                    continue  # Font names and point sizes.
                if entry['compression'] or data[:4] != b'FNTS':
                    raise ValueError(f'Unexpected font format at {container} slot {slot}')
                glyphs, = struct.unpack_from('<H', data, 10)
                table = u32(data, 20)
                cells = [struct.unpack_from('<HBBHH', data, table + i * 12) for i in range(glyphs)]
                right = max(x + w for _, w, _, x, _ in cells)
                width = 1 << (right - 1).bit_length()
                pixel_bytes = u32(data, 24) - (16 + u32(data, 28))
                rows, remainder = divmod(2 * pixel_bytes, width)
                if remainder or max(y + h for _, _, h, _, y in cells) + 1 != rows:
                    raise ValueError(f'Inconsistent atlas bounds at {container} slot {slot}')
                checked = known_rows.get(slot, rows) if container == 'UIS_FONT' else rows
                pixels = font_rgba(data, width, checked)
                record = dict(archive=container, slot=slot, width=width, rows=rows, checked_rows=checked,
                              glyphs=glyphs, rgba_sha256=hashlib.sha256(pixels).hexdigest(),
                              matching_capture_files=0, example_capture='')
                records.append(record)
                by_prefix[width, pixels[:4 * width * 4]].append((record, pixels))

    for path in sorted(captures.rglob('tex_*.rgba')):
        shape = path.with_suffix('.ppm')
        if not shape.is_file():
            continue
        with shape.open('rb') as image:
            if image.readline().strip() != b'P6':
                continue
            width, height = map(int, image.readline().split())
        if width not in (128, 256, 512) or path.stat().st_size != width * height * 4:
            continue
        with path.open('rb') as stream:
            prefix = stream.read(4 * width * 4)
            candidates = by_prefix.get((width, prefix))
            if not candidates:
                continue
            captured = prefix + stream.read()
        for record, expected in candidates:
            if captured.startswith(expected):
                record['matching_capture_files'] += 1
                if not record['example_capture']:
                    record['example_capture'] = str(path)
    with output.open('w', newline='') as stream:
        writer = csv.DictWriter(stream, fieldnames=records[0], lineterminator='\n')
        writer.writeheader()
        writer.writerows(records)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('iso', 'captures', 'output'):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    inventory(args.iso, args.captures, args.output)
