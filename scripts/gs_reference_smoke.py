#!/usr/bin/env python3
"""Validate a PCSX2 GSRunner's headless dump-to-PNG path, without game data.

Uses the documented v2.8.2 dump container and supported legacy GS freeze v8.
This is a synthetic transport check, not game rendering accuracy qualification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import zlib

LEGACY_FREEZE_V8_BYTES = 4194752


def make_dump():
    # Freeze field order: version, 15 global + 24 context + internal GSVertex,
    # obsolete GIF register, transfer x/y, VRAM, four tag/cursor pairs, Q.
    # Internal UV/FOG are 32 bits each; the obsolete GIFReg is 64 bits.
    # Nonzero VRAM plus destination blending catches a misplaced VRAM start.
    vram = bytearray(4194304)
    struct.pack_into('<I', vram, 0, 0x80402010)
    state = (struct.pack('<I', 8) + bytes(15 * 8 + 24 * 8 + 32 + 8 + 8)
             + vram + bytes(4 * 20) + struct.pack('<f', 1))
    if len(state) != LEGACY_FREEZE_V8_BYTES:
        raise ValueError('Incorrect legacy GS freeze size')
    regs = bytearray(8192)
    def reg(at, value):
        struct.pack_into('<Q', regs, at, value)
    reg(0x00, 1 | 0x80 | (128 << 8))
    reg(0x10, 2 << 13)  # NTSC CMOD
    reg(0x20, 2)  # progressive output, frame mode
    reg(0x70, 1 << 9)
    reg(0x80, 632 | (25 << 12) | (3 << 23) | (255 << 32) | (63 << 44))
    reg(0x1000, 0x551B4000)
    serial = b'SYNTHETIC'
    header = struct.pack('<9I', 8, len(state), 36, len(serial), 0, 0, 0, 36 + len(serial), 0)
    result = bytearray(struct.pack('<II', 0xFFFFFFFF, len(header) + len(serial)) + header + serial + state + regs)
    # Complete packed A+D packet: 64x64 sprite blended halfway with saved VRAM.
    values = [(0x1A, 1), (0x46, 1), (0x18, 0), (0x40, (63 << 16) | (63 << 48)),
              (0x4C, 1 << 16), (0x4E, 1 << 32), (0x47, 0), (0, 6 | 64),
              (1, 0x80302010), (0x42, (64 << 32) | 0x64),
              (5, 0), (5, (64 * 16) | ((64 * 16) << 16))]
    packet = struct.pack('<QQ', len(values) | (1 << 15) | (1 << 60), 14)
    packet += b''.join(struct.pack('<QQ', value, register) for register, value in values)
    for frame in range(4):
        # Change the image before every VSync to calibrate screenshot labels.
        # GSRunner updates its filename counter after posting that VSync, so
        # frame00001 is the second VSync, not the first.
        color = 0x80000000 | ((frame + 1) * 32) | (((frame + 1) * 16) << 8) | (((frame + 1) * 8) << 16)
        changing_packet = bytearray(packet)
        struct.pack_into('<Q', changing_packet, 16 + 8 * 16, color)
        result += struct.pack('<BBI', 0, 2, len(changing_packet)) + changing_packet
        reg(0x1000, 0x551B4000 | ((frame & 1) << 13))
        result += b'\3' + regs + bytes([1, frame & 1])
    return result


def read_png(path):
    """Decode the reference writer's noninterlaced 8-bit RGB(A) losslessly."""
    data = path.read_bytes()
    if data[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError('Invalid PNG signature')
    at, image, header, ended = 8, bytearray(), None, False
    while at + 12 <= len(data):
        size, = struct.unpack_from('>I', data, at)
        kind = data[at + 4:at + 8]
        if size > len(data) - at - 12:
            raise ValueError('Truncated PNG chunk')
        payload = data[at + 8:at + 8 + size]
        crc, = struct.unpack_from('>I', data, at + 8 + size)
        if zlib.crc32(kind + payload) & 0xFFFFFFFF != crc:
            raise ValueError('PNG chunk CRC mismatch')
        at += size + 12
        if kind == b'IHDR':
            if header is not None or len(payload) != 13:
                raise ValueError('Invalid PNG header')
            header = struct.unpack('>IIBBBBB', payload)
        elif kind == b'IDAT':
            image += payload
        elif kind == b'IEND':
            ended = True
            break
    if header is None or not ended or at != len(data):
        raise ValueError('Incomplete PNG')
    width, height, depth, color, compression, filtering, interlace = header
    if not (0 < width <= 4096 and 0 < height <= 4096 and depth == 8 and color in (2, 6)
            and compression == filtering == interlace == 0):
        raise ValueError('Unsupported PNG encoding or dimensions')
    channels = 3 if color == 2 else 4
    stride = width * channels
    expected = height * (stride + 1)
    decoder = zlib.decompressobj()
    raw = decoder.decompress(image, expected + 1)
    if len(raw) != expected or not decoder.eof or decoder.unused_data or decoder.unconsumed_tail:
        raise ValueError('Invalid PNG image length')
    rgb, previous = bytearray(), bytearray(stride)
    for y in range(height):
        begin = y * (stride + 1)
        method = raw[begin]
        row = bytearray(raw[begin + 1:begin + 1 + stride])
        if method > 4:
            raise ValueError('Invalid PNG row filter')
        for x in range(stride):
            a, b, c = (row[x - channels] if x >= channels else 0), previous[x], (previous[x - channels] if x >= channels else 0)
            if method == 1:
                predictor = a
            elif method == 2:
                predictor = b
            elif method == 3:
                predictor = (a + b) // 2
            elif method == 4:
                p = a + b - c
                distances = abs(p - a), abs(p - b), abs(p - c)
                predictor = (a, b, c)[distances.index(min(distances))]
            else:
                predictor = 0
            row[x] = (row[x] + predictor) & 255
        for x in range(0, stride, channels):
            rgb += row[x:x + 3]
        previous = row
    return width, height, bytes(rgb)


def smoke(runner, workdir):
    runner = runner.resolve(strict=True)
    workdir = workdir.resolve()
    workdir.mkdir(parents=True, exist_ok=False)  # Never accept stale output.
    source = workdir / 'sprite.gs'
    source.write_bytes(make_dump())
    ini = workdir / 'reference.ini'
    ini.write_text('[EmuCore/GS]\nScreenshotSize = 2\ndeinterlace_mode = 1\nlinear_present_mode = 0\n')
    command = [str(runner), '-surfaceless', '-renderer', 'sw', '-swthreads', '0',
               '-noshadercache', '-ini', str(ini), '-loop', '1', '-dumpdir', str(workdir / 'output'), str(source)]
    with (workdir / 'replay.log').open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=log, timeout=60)
    if result.returncode:
        raise ValueError('Reference runner failed; see ' + str(workdir / 'replay.log'))
    files = sorted((workdir / 'output').glob('*.png'))
    if [p.name for p in files] != ['sprite_frame00001.png', 'sprite_frame00002.png', 'sprite_frame00003.png']:
        raise ValueError('Missing or unexpected reference frames')
    frames = []
    background, sentinel = [0, 0, 0], [16, 32, 64]
    expected_frames = []
    for ordinal in range(1, 5):
        source_rgb = [ordinal * 32, ordinal * 16, ordinal * 8]
        background = [(a + b) // 2 for a, b in zip(background, source_rgb)]
        sentinel = [(a + b) // 2 for a, b in zip(sentinel, source_rgb)]
        expected_frames.append((bytes(sentinel) + bytes(background) * (64 * 64 - 1),
                                list(background), list(sentinel)))
    for vsync_ordinal, path in enumerate(files, 2):
        width, height, rgb = read_png(path)
        expected, background, sentinel = expected_frames[vsync_ordinal - 1]
        if (width, height) != (64, 64) or rgb != expected:
            raise ValueError('Reference sprite pixels differ: ' + str(path))
        frames.append(dict(path=str(path), width=width, height=height,
                           sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                           rgb_sha256=hashlib.sha256(rgb).hexdigest(), exact_pixels=64 * 64,
                           vsync_ordinal=vsync_ordinal, expected_background_rgb=background,
                           expected_saved_vram_sentinel_rgb=sentinel))
    report = dict(kind='synthetic_gs_dump_transport_smoke', passed=True, command=command,
                  runner_sha256=hashlib.sha256(runner.read_bytes()).hexdigest(),
                  dump_sha256=hashlib.sha256(source.read_bytes()).hexdigest(), frames=frames,
                  screenshot_label_equals_vsync_ordinal_minus_one=True,
                  legacy_freeze_v8_bytes=LEGACY_FREEZE_V8_BYTES,
                  nonzero_initial_vram_sentinel_verified=True,
                  game_rendering_accuracy_proven=False, hardware_rendering_accuracy_proven=False)
    (workdir / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner', required=True, type=Path)
    parser.add_argument('--workdir', required=True, type=Path)
    args = parser.parse_args()
    try:
        report = smoke(args.runner, args.workdir)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, str(error) + '\n')
    print(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
