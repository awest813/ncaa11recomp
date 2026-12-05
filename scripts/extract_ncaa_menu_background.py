#!/usr/bin/env python3
"""Export the original NCAA 11 Game Modes chalkboard background as a local PNG master."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import struct
import zlib

from audit_ncaa_assets import Image, Span, mmap_descriptors, terf_records


CONTAINER = 'DATA/UIS_MMBG.DAT'
SLOT = 18


def decode_indices(data, size):
    if not data or data[0] != 0 or not 0 < size <= 4096 * 4096:
        raise ValueError('unsupported MMAP mode 3 stream header')
    output = bytearray()
    cursor = 1
    while cursor < len(data):
        command = data[cursor]
        cursor += 1
        if not command:
            if cursor != len(data) or len(output) != size:
                raise ValueError('MMAP mode 3 stream length mismatch')
            return bytes(output)
        count = command & 0x7f
        if not count or len(output) + count > size:
            raise ValueError('invalid MMAP mode 3 run length')
        if command & 0x80:
            end = cursor + count
            if end > len(data):
                raise ValueError('truncated MMAP literal run')
            output.extend(data[cursor:end])
            cursor = end
        else:
            if cursor + 2 > len(data):
                raise ValueError('truncated MMAP match')
            distance, = struct.unpack_from('<H', data, cursor)
            cursor += 2
            if not 0 < distance <= len(output):
                raise ValueError('invalid MMAP match distance')
            start = len(output) - distance
            pattern = output[start:start + count]
            output.extend((pattern * ((count + len(pattern) - 1) // len(pattern)))[:count])
    raise ValueError('missing MMAP mode 3 terminator')


def png_rgba(width, height, pixels):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))

    rows = b''.join(b'\0' + pixels[at:at + width * 4] for at in range(0, len(pixels), width * 4))
    return (b'\x89PNG\r\n\x1a\n'
            + chunk(b'IHDR', struct.pack('>IIBBBBB', width, height, 8, 6, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress(rows))
            + chunk(b'IEND', b''))


def decode_one_4bit(record):
    """Decode one mode-3 image with a 16-entry RGBA palette."""
    span = Span(io.BytesIO(record), 0, len(record))
    groups, entries = mmap_descriptors(span, dict(offset=0, bytes=len(record)))
    if groups != 1 or len(entries) != 1:
        raise ValueError('expected one MMAP group and descriptor')
    width, height, flags, mode, size, offset = entries[0]
    if (flags, mode) != (0, 3):
        raise ValueError('expected a mode 3 4-bit MMAP image')
    packed = decode_indices(record[offset:offset + size], (width * height + 1) // 2)
    palette_table, palette_end = struct.unpack_from('<II', record, 28)
    if not offset + size <= palette_table <= palette_end - 12 <= len(record) - 12:
        raise ValueError('invalid MMAP palette table bounds')
    flags, mode, palette_size, palette_start = struct.unpack_from('<HHII', record, palette_table)
    if (flags, mode, palette_size) != (0, 3, 64):
        raise ValueError('unexpected 4-bit MMAP palette format')
    if not palette_table + 12 <= palette_start <= palette_end - palette_size:
        raise ValueError('invalid MMAP palette payload bounds')
    palette = record[palette_start:palette_start + palette_size]
    colors = [bytes((r, g, b, min(255, a * 2))) for r, g, b, a in struct.iter_unpack('4B', palette)]
    pixels = b''.join(colors[index] for value in packed for index in (value & 15, value >> 4))
    return width, height, pixels[:4 * width * height], packed, palette


def gs_rgb(path, width, height):
    tag, dimensions, maximum, raw = path.read_bytes().split(b'\n', 3)
    stride, rows = map(int, dimensions.split())
    if (tag, maximum) != (b'P6', b'255') or width > stride or height > rows or len(raw) != stride * rows * 3:
        raise ValueError('invalid GS RGB capture dimensions')
    return b''.join(raw[y * stride * 3:(y * stride + width) * 3] for y in range(height))


def extract(iso_path, out, gs_texture=None):
    image = Image(iso_path)
    with image.file:
        entry = image.find(CONTAINER)
        if entry is None:
            raise ValueError(f'missing ISO file {CONTAINER}')
        name, layer, sector, size = entry
        span = Span(image.file, sector * 2048, size)
        record = terf_records(span)[0][SLOT]
        if record['compression'] != 0:
            raise ValueError('unexpected TERF compression on menu background')
        data = span.read(record['offset'], record['bytes'])
        width, height, pixels, packed, palette = decode_one_4bit(data)
        if (width, height) != (300, 210):
            raise ValueError('unexpected menu background dimensions')
    png = png_rgba(width, height, pixels)
    manifest = dict(container=name, layer=layer.index, terf_slot=SLOT,
                    archive_offset=record['offset'], mmap_descriptor=0,
                    mode=3, indexed_bits=4, native_width=width, native_height=height,
                    target_canvas=[1280, 720], stage='original_source', alpha='PS2 0x80 maps to 255',
                    record_sha256=hashlib.sha256(data).hexdigest(),
                    packed_indices_sha256=hashlib.sha256(packed).hexdigest(),
                    palette_sha256=hashlib.sha256(palette).hexdigest(),
                    rgba_sha256=hashlib.sha256(pixels).hexdigest(),
                    png_sha256=hashlib.sha256(png).hexdigest())
    if gs_texture:
        capture = gs_rgb(gs_texture, width, height)
        rgb = b''.join(pixels[k:k + 3] for k in range(0, len(pixels), 4))
        if capture != rgb:
            raise ValueError('menu source RGB differs from GS capture')
        manifest['gs_rgb_verification'] = dict(file=gs_texture.name, matched_pixels=width * height,
                                              sha256=hashlib.sha256(capture).hexdigest())
    out.mkdir(parents=True, exist_ok=True)
    (out / 'game-modes-chalkboard-original.png').write_bytes(png)
    (out / 'game-modes-chalkboard-original.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('output_dir', type=Path)
    parser.add_argument('--gs-texture', type=Path, help='Verify RGB against a PPM from the Game Modes draw')
    args = parser.parse_args()
    extract(args.iso, args.output_dir, args.gs_texture)
