#!/usr/bin/env python3
"""Inventory field texture planes and geometry records in NCAA Football 11."""

import argparse
from collections import Counter
import hashlib
import io
import json
from pathlib import Path
import struct

from audit_ncaa_assets import Image, Span, mmap_descriptors
from ea_madden import decode_method5
from match_ncaa_asset_captures import archive


def write_upscaled_planes(data, groups, descriptors, output, slot):
    from PIL import Image as Raster

    palette_count = struct.unpack_from('<I', data, 16)[0]
    table, limit = struct.unpack_from('<II', data, 28)
    if palette_count != groups or len(descriptors) % groups or table + groups * 12 > limit or limit > len(data):
        raise ValueError(f'Slot {slot} has an unverified palette layout')
    per_group = len(descriptors) // groups
    palettes = []
    for group in range(groups):
        flags, mode, size, offset = struct.unpack_from('<HHII', data, table + group * 12)
        if (flags, mode, size) != (0, 3, 64) or not table + groups * 12 <= offset <= limit - size:
            raise ValueError(f'Slot {slot} has an unsupported palette')
        rgba = bytearray(data[offset:offset + size])
        rgba[3::4] = bytes(min(255, alpha * 2) for alpha in rgba[3::4])
        palettes.append(rgba)
    low = bytes(value & 15 for value in range(256))
    high = bytes(value >> 4 for value in range(256))
    exported = []
    for index, (w, h, flags, mode, size, offset) in enumerate(descriptors):
        packed_bytes = (w * h + 1) // 2
        if (flags, mode) != (0, 0) or packed_bytes > size or offset + size > table:
            raise ValueError(f'Slot {slot} descriptor {index} has unsupported pixel data')
        pixels = data[offset:offset + packed_bytes]
        indices = bytearray(2 * packed_bytes)
        indices[0::2] = pixels.translate(low)
        indices[1::2] = pixels.translate(high)
        image = Raster.frombytes('P', (w, h), bytes(indices[:w * h]))
        image.putpalette(bytes(palettes[index // per_group]), 'RGBA')
        scaled = image.convert('RGBA').resize((w * 2, h * 2), Raster.Resampling.LANCZOS)
        filename = f'{slot:04d}-{index:02d}.png'
        scaled.save(output / filename)
        exported.append(filename)
    return exported


def inventory(iso, upscale_dir=None):
    image = Image(iso)
    rows = []
    if upscale_dir:
        upscale_dir.mkdir(parents=True, exist_ok=False)
    with image.file:
        sector, span, records = archive(image, 'DATA/FLDDATA.DAT')
        for entry in records:
            stored = span.read(entry['offset'], entry['bytes'])
            method = entry['compression']
            row = {'slot': entry['index'], 'bytes': len(stored), 'method': method}
            rows.append(row)
            if not stored:
                row['kind'] = 'empty'
                continue
            row['iso_offset'] = sector * 2048 + entry['offset']
            row['stored_sha256'] = hashlib.sha256(stored).hexdigest()
            try:
                if method not in (0, 5):
                    raise ValueError(f'Unsupported TERF method {method}')
                data = decode_method5(stored, entry['decoded_bytes']) if method == 5 else stored
            except ValueError as error:
                row.update(kind='needs-decoder', error=str(error))
                continue
            if data.startswith(b'SMF\0'):
                row['kind'] = 'SMF'
                continue
            if not data.startswith(b'MMAP'):
                row.update(kind='unknown', signature=data[:4].hex())
                continue
            row['kind'] = 'MMAP'
            try:
                groups, descriptors = mmap_descriptors(
                    Span(io.BytesIO(data), 0, len(data)), {'offset': 0, 'bytes': len(data)}, max_dimension=20480)
            except ValueError as error:
                row['descriptor_error'] = str(error)
                continue
            row['groups'] = groups
            row['planes'] = [
                dict(descriptor=index, width=w, height=h, flags=flags, mode=mode, bytes=size,
                     sha256=hashlib.sha256(data[at:at + size]).hexdigest())
                for index, (w, h, flags, mode, size, at) in enumerate(descriptors)
            ]
            if upscale_dir:
                row['upscaled'] = write_upscaled_planes(data, groups, descriptors, upscale_dir, row['slot'])
    return {
        'counts': dict(Counter(row['kind'] for row in rows)),
        'texture_planes': sum(len(row.get('planes', ())) for row in rows),
        'unparsed_mmap_records': sum('descriptor_error' in row for row in rows),
        'exported_planes': sum(len(row.get('upscaled', ())) for row in rows),
        'records': rows,
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('--upscale-dir', type=Path, help='Export each field plane at 2× into a new local directory')
    args = parser.parse_args()
    print(json.dumps(inventory(args.iso, args.upscale_dir), indent=2))
