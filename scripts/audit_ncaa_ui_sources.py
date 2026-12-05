#!/usr/bin/env python3
"""Verify original NCAA 11 UI pixels from the ISO against live GS captures."""

import argparse
import hashlib
import io
import json
from pathlib import Path
import struct

from audit_ncaa_assets import Image, Span, mmap_descriptors, u32
from extract_ncaa_menu_background import decode_indices, decode_one_4bit
from match_ncaa_asset_captures import archive


# Heights describe active font rows only. The GS allocates power-of-two
# textures and can expose unrelated data in the rows past an FNTS atlas.
FONTS = (
    ('menu-text', 9, 256, 184, 'menu', 7),
    ('prompt-text', 2, 256, 96, 'menu', 28),
    ('play-call-text', 0, 128, 125, 'play-call', 454),
)
TEAM_FONTS = (
    ('team-name-text', 6, 256, 101, 'team', 25),
    ('team-rating-text', 8, 256, 127, 'team', 30),
)
IMAGES = (
    ('circle-icon', 'UIS_COMN', 0, 32, 32, 'menu', 31),
    ('square-icon', 'UIS_COMN', 1, 32, 32, 'menu', 33),
    ('triangle-icon', 'UIS_COMN', 2, 32, 32, 'play-call', 458),
    ('cross-icon', 'UIS_COMN', 3, 32, 32, 'menu', 8),
    ('scoreboard-badge', 'UIS_COMN', 7, 64, 64, 'play-call', 529),
    ('l2-icon', 'UIS_COMN', 10, 32, 32, 'play-call', 455),
    ('r2-icon', 'UIS_COMN', 12, 32, 32, 'play-call', 453),
    ('dpad-icon', 'UIS_COMN', 44, 32, 32, 'play-call', 464),
    ('whistle', 'UIS_MMBG', 19, 64, 512, 'menu', 4),
)
REPLAY_IMAGES = (
    ('l1-icon', 'UIS_COMN', 9, 32, 32, 'replay', 1342),
    ('r1-icon', 'UIS_COMN', 11, 32, 32, 'replay', 1343),
    ('replay-ring', 'UIS_COMN', 4, 32, 32, 'replay', 1353),
    ('replay-dpad', 'UIS_COMN', 8, 32, 32, 'replay', 1344),
    ('replay-stop', 'UIS_COMN', 13, 32, 32, 'replay', 1347),
    ('replay-play', 'UIS_COMN', 14, 32, 32, 'replay', 1348),
    ('replay-left-stick', 'UIS_COMN', 22, 32, 32, 'replay', 1338),
    ('replay-right-stick', 'UIS_COMN', 23, 32, 32, 'replay', 1350),
    ('replay-l3', 'UIS_COMN', 67, 32, 32, 'replay', 1357),
    ('replay-arrow', 'UIS_IG', 1, 32, 32, 'replay', 1351),
    ('replay-camera-arrows', 'UIS_IG', 0, 64, 64, 'replay', 1345),
    ('replay-panel-corner', 'UIS_COMN', 55, 16, 16, 'replay', 1335),
)
MODE_IMAGES = (
    ('mode-highlight', 'UIS_COMN', 6, 64, 64, 'dynasty', 26),
    ('mode-panel-corner', 'UIS_COMN', 51, 16, 16, 'dynasty', 12),
    ('hud-panel-corner', 'UIS_COMN', 50, 8, 8, 'road-to-glory', 632),
    ('team-tab-outline', 'UIS_COMN', 70, 64, 32, 'team', 32),
    ('team-rule', 'UIS_COMN', 81, 256, 4, 'team', 10),
    ('hud-field-diagram', 'UIS_COMN', 84, 512, 256, 'road-to-glory', 615),
    ('team-title-art', 'UIS_MMBG', 10, 512, 256, 'team', 6),
    ('team-stadium-icon', 'UIS_FE', 15, 64, 32, 'team', 31),
    ('mode-panel-gradient', 'UIS_FE', 20, 8, 8, 'dynasty', 25),
    ('hud-player-marker', 'UIS_IG', 7, 32, 16, 'road-to-glory', 623),
    ('team-highlight-rule', 'UIS_MMBG', 22, 257, 33, 'team', 24),
    ('team-panel-rule', 'UIS_MMBG', 24, 256, 16, 'team', 33),
    ('dynasty-background', 'UIS_MMBG', 32, 150, 85, 'dynasty', 11),
)
TITLE_IMAGES = (
    ('start-screen-art', 'UIS_FE', 36, 512, 256, 'title', 7),
    ('start-screen-prompt', 'UIS_FE', 14, 256, 32, 'title', 8),
)


def font_rgba(data, width, height):
    if len(data) < 32 or data[:4] != b'FNTS' or u32(data, 20) != 32:
        raise ValueError('unsupported FNTS header')
    start, limit = 16 + u32(data, 28), u32(data, 24)
    end = start + width * height // 2
    if not 32 <= start < end <= limit <= len(data):
        raise ValueError('FNTS atlas exceeds the pixel region')
    ramp = [bytes((255, 255, 255, index * 128 // 15)) for index in range(16)]
    return b''.join(ramp[index] for byte in data[start:end] for index in (byte & 15, byte >> 4))


def compressed_8_bit_rgba(data, width, height):
    span = Span(io.BytesIO(data), 0, len(data))
    groups, descriptors = mmap_descriptors(span, dict(offset=0, bytes=len(data)))
    if groups != 1 or len(descriptors) != 1 or u32(data, 16) != 1:
        raise ValueError('expected one MMAP image and palette')
    w, h, flags, mode, size, offset = descriptors[0]
    if (w, h, flags, mode) != (width, height, 1, 3):
        raise ValueError('expected the audited mode-3 8-bit MMAP image')
    table, limit = struct.unpack_from('<II', data, 28)
    if not offset + size <= table <= limit - 12 <= len(data) - 12:
        raise ValueError('invalid MMAP palette table bounds')
    flags, mode, size_palette, start = struct.unpack_from('<HHII', data, table)
    if (flags, mode, size_palette) != (1, 3, 1024) or not table + 12 <= start <= limit - 1024:
        raise ValueError('invalid MMAP palette descriptor')
    palette = [data[at:at + 4] for at in range(start, start + 1024, 4)]
    indices = decode_indices(data[offset:offset + size], w * h)
    # The 256-entry CSM1 palette swaps index bits 3 and 4.
    return b''.join(palette[(i & ~24) | ((i & 8) << 1) | ((i & 16) >> 1)] for i in indices)


def raw_indices_rgba(record, width, height, flags, start, size):
    colors = 256 if flags else 16
    pixels = width * height
    table, limit = struct.unpack_from('<II', record, 28)
    pixel_bytes = pixels if flags else (pixels + 1) // 2
    if size not in (pixel_bytes, (pixel_bytes + 31) & ~31) or not start + size <= table <= limit - 12 <= len(record) - 12:
        raise ValueError('invalid raw MMAP image bounds')
    palette_flags, mode, size_palette, at = struct.unpack_from('<HHII', record, table)
    if (palette_flags, mode, size_palette) != (flags, 3, colors * 4) or not table + 12 <= at <= limit - size_palette:
        raise ValueError('invalid raw MMAP palette')
    palette = [record[at + i * 4:at + (i + 1) * 4] for i in range(colors)]
    indices = record[start:start + pixel_bytes]
    if flags:
        return b''.join(palette[(index & ~24) | ((index & 8) << 1) | ((index & 16) >> 1)] for index in indices)
    return b''.join(palette[index] for byte in indices for index in (byte & 15, byte >> 4))[:pixels * 4]


def rgba_image(record):
    span = Span(io.BytesIO(record), 0, len(record))
    groups, descriptors = mmap_descriptors(span, dict(offset=0, bytes=len(record)))
    if groups != 1 or len(descriptors) != 1:
        raise ValueError('multiple image descriptors')
    width, height, flags, mode, size, offset = descriptors[0]
    if flags in (0, 1) and mode == 0:
        return width, height, raw_indices_rgba(record, width, height, flags, offset, size)
    if (flags, mode) == (1, 3):
        return width, height, compressed_8_bit_rgba(record, width, height)
    if (flags, mode) != (0, 3):
        raise ValueError('unhandled image encoding')
    _, _, _, packed, palette = decode_one_4bit(record)
    colors = [palette[i:i + 4] for i in range(0, len(palette), 4)]
    pixels = b''.join(colors[index] for byte in packed for index in (byte & 15, byte >> 4))
    return width, height, pixels[:width * height * 4]


def image_rgba(data, width, height):
    w, h, pixels = rgba_image(data)
    if (w, h) != (width, height):
        raise ValueError('indexed image dimensions do not match the audited asset')
    return pixels


def captured_rgba(capture, width, height):
    with capture.with_suffix('.ppm').open('rb') as ppm:
        if ppm.readline().strip() != b'P6':
            raise ValueError(f'{capture}: unexpected capture format')
        stride, rows = map(int, ppm.readline().split())
    pixels = capture.read_bytes()
    if width > stride or height > rows or len(pixels) != stride * rows * 4:
        raise ValueError(f'{capture}: invalid capture dimensions')
    return b''.join(pixels[y * stride * 4:(y * stride + width) * 4] for y in range(height))


def audit(iso, captures):
    image = Image(iso)
    with image.file:
        fonts = FONTS + TEAM_FONTS if 'team' in captures else FONTS
        sources = [(name, 'UIS_FONT', slot, w, h, group, index, font_rgba)
                   for name, slot, w, h, group, index in fonts]
        sources.extend((*item, image_rgba) for item in IMAGES)
        if 'replay' in captures:
            sources.extend((*item, image_rgba) for item in REPLAY_IMAGES)
        sources.extend((*item, image_rgba) for item in MODE_IMAGES if item[-2] in captures)
        if 'title' in captures:
            sources.extend((*item, image_rgba) for item in TITLE_IMAGES)
        for name, container, slot, w, h, group, index, decode in sources:
            filename = f'DATA/{container}.DAT'
            sector, span, entries = archive(image, filename)
            entry = entries[slot]
            if entry['compression'] != 0:
                raise ValueError(f'{filename} slot {slot}: expected an uncompressed TERF record')
            record = span.read(entry['offset'], entry['bytes'])
            pixels = decode(record, w, h)
            choices = list(captures[group].glob(f'tex_{index:06d}_*.rgba'))
            if len(choices) != 1:
                raise ValueError(f'{name}: expected one RGBA GS capture')
            capture, = choices
            if pixels != captured_rgba(capture, w, h):
                raise ValueError(f'{name}: decoded source differs from the live RGBA pixels')
            yield dict(asset=name, container=filename, terf_slot=slot, source_size=[w, h],
                       iso_offset=sector * 2048 + entry['offset'], record_bytes=len(record),
                       record_sha256=hashlib.sha256(record).hexdigest(),
                       source_rgba_sha256=hashlib.sha256(pixels).hexdigest(), capture=capture.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('iso', type=Path)
    parser.add_argument('--menu-capture', type=Path, required=True)
    parser.add_argument('--play-call-capture', type=Path, required=True)
    parser.add_argument('--team-capture', type=Path, help='RGBA captures from the team-select checkpoint at field 4000')
    parser.add_argument('--replay-capture', type=Path, help='RGBA captures from Instant Replay at field 86340')
    parser.add_argument('--dynasty-capture', type=Path, help='RGBA captures from the Dynasty hub at field 153080')
    parser.add_argument('--road-to-glory-capture', type=Path, help='RGBA captures from Road to Glory gameplay at field 53840')
    parser.add_argument('--title-capture', type=Path, help='RGBA captures from the Press Start screen at field 1200')
    args = parser.parse_args()
    captures = {'menu': args.menu_capture, 'play-call': args.play_call_capture}
    if args.team_capture:
        captures['team'] = args.team_capture
    if args.replay_capture:
        captures['replay'] = args.replay_capture
    if args.dynasty_capture:
        captures['dynasty'] = args.dynasty_capture
    if args.road_to_glory_capture:
        captures['road-to-glory'] = args.road_to_glory_capture
    if args.title_capture:
        captures['title'] = args.title_capture
    print(json.dumps(list(audit(args.iso, captures)), indent=2))
