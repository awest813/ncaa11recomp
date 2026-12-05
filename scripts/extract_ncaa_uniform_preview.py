#!/usr/bin/env python3
"""Export pilot uniform atlas previews for inspecting school and variant identity."""

import argparse
import io
from pathlib import Path
import struct
import sys

from audit_ncaa_assets import Image, Span, mmap_descriptors, u32
from audit_ncaa_method5 import mmap_group_names
from ea_madden import decode_method5
from extract_ncaa_menu_background import png_rgba
from match_ncaa_asset_captures import archive


BODY_LAYOUTS = {
    ('HELMET', 'SHOE', 'HIP', 'SHOULDER', 'TORSO', 'NUM0', 'NUM2'): (
        (2, 7, 256), (4, 15, 256), (0, 0, 128),
    ),
    ('HIPTHIGH',): ((0, 0, 256),),
    ('TORSOSLEEVE',): ((0, 0, 256),),
    ('HELMET',): ((0, 0, 128),),
}


def materials(archive_span, record):
    if not record['bytes'] or record['compression'] != 5:
        raise ValueError('expected a method 5 uniform record')
    source = archive_span.read(record['offset'], record['bytes'])
    data = decode_method5(source, record['decoded_bytes'])
    groups, images = mmap_descriptors(Span(io.BytesIO(data), 0, len(data)), dict(offset=0, bytes=len(data)))
    names = tuple(mmap_group_names(data, groups).split('|'))
    layout = ((0, 0, 256), (1, 4, 256), (2, 8, 128)) if names[:3] == (
        'HIPTHIGH', 'TORSOSLEEVE', 'HELMET') else BODY_LAYOUTS.get(names)
    if layout is None:
        raise ValueError('This record does not have a supported body or helmet atlas')
    palette_table, names_at = u32(data, 28), u32(data, 32)
    palette_count = u32(data, 16)
    palette_data = palette_table + palette_count * 12
    for palette_index, first, height in layout:
        dimensions = [(256 >> level, height >> level) for level in range(4)]
        dims = [descriptor[:2] for descriptor in images[first:first + 4]]
        if dims != dimensions:
            raise ValueError('unsupported uniform mip layout')
        width, height, flags, mode, size, offset = images[first]
        if (flags, mode, size) != (1, 0, width * height):
            raise ValueError('unsupported uniform pixel layout')
        entry = palette_table + palette_index * 12
        if not offset + size <= palette_table <= entry < palette_data <= names_at <= len(data):
            raise ValueError('invalid uniform palette table')
        flags, mode, count, palette_start = struct.unpack_from('<HHII', data, entry)
        if ((flags, mode, count) != (1, 3, 1024)
                or not palette_data <= palette_start <= names_at - count):
            raise ValueError('invalid uniform palette descriptor')
        palette = data[palette_start:palette_start + count]
        # GS CSM1 swaps index bits 3 and 4 in the 256-color palette.
        colors = [palette[at:at + 4] for at in range(0, len(palette), 4)]
        rgba = b''.join(colors[(v & 0xe7) | ((v & 8) << 1) | ((v & 16) >> 1)]
                        for v in data[offset:offset + size])
        yield names[palette_index], (width, height), rgba


def preview(archive_span, record):
    for name, (width, height), rgba in materials(archive_span, record):
        pixels = bytearray(rgba)
        pixels[3::4] = bytes(min(255, alpha * 2) for alpha in rgba[3::4])
        yield name, png_rgba(width, height, pixels)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('output_dir', type=Path)
    parser.add_argument('slots', nargs='+', type=int)
    args = parser.parse_args()
    image = Image(args.iso)
    args.output_dir.mkdir(parents=True, exist_ok=True)
    failures = 0
    with image.file:
        _, span, records = archive(image, 'DATA/UNIFORM.DAT')
        for slot in args.slots:
            if not 0 <= slot < len(records):
                raise ValueError(f'uniform slot out of range: {slot}')
            try:
                decoded = list(preview(span, records[slot]))
            except ValueError as error:
                print(f'{slot}: {error}', file=sys.stderr)
                failures += 1
                continue
            for group, png in decoded:
                (args.output_dir / f'{slot}-{group}.png').write_bytes(png)
    raise SystemExit(bool(failures))
