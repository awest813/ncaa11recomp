#!/usr/bin/env python3
"""Reproduce batch-dependent STQ precision in the pinned independent GS renderer.

ROM-free inputs are submitted both as a GS dump and through GIF DMA by a tiny
EE ELF. No game data or native VRAM snapshot is used. This diagnoses a proxy
limitation; it does not choose the console's correct STQ precision policy.
"""
import argparse
import hashlib
import json
import lzma
import os
from pathlib import Path
import re
import struct
import subprocess

from build_gs_stream_reference import verify_source
from gs_reference_smoke import make_dump, read_png
from gs_stq_reference import packet
from gt4_core import elf

ROOT = Path(__file__).resolve().parents[1]
SCENES = [
    ('mixed-unsplit', 1, False, False, 3),
    ('mixed-split', 1, True, False, 3),
    ('same-depth', 0, False, False, 3),
    ('varying-depth', 2, True, False, 3),
    ('fixed-uv', 1, False, True, 3),
    ('sprite', 1, False, False, 6),
]


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_inputs():
    source = make_dump()
    header_size = struct.unpack_from('<I', source, 4)[0]
    state_size = struct.unpack_from('<I', source, 12)[0]
    regs_at = 8 + header_size + state_size
    regs = source[regs_at:regs_at + 8192]
    dump = bytearray(source[:regs_at + 8192])
    vram_at = 8 + header_size + 364
    dump[vram_at:vram_at + 4] = bytes(4)  # Remove the smoke test's sentinel.
    assert not any(dump[vram_at:vram_at + (4 << 20)])
    gif = bytearray()

    def submit(values):
        nonlocal dump
        record = packet(values)
        dump += record
        gif.extend(record[6:])

    submit([(0x50, (256 << 32) | (1 << 48)), (0x51, 0),
            (0x52, 16 | (16 << 32)), (0x53, 0)])
    image = struct.pack('<QQ', 64 | (1 << 15) | (2 << 58), 0)
    image += b''.join(struct.pack('<I', 0x80302010 if x == 0 else 0x80605040)
                      for y in range(16) for x in range(16))
    dump += struct.pack('<BBI', 0, 2, len(image)) + image
    gif.extend(image)
    submit([(0x46, 1), (0x18, 0), (0x4C, 1 << 16), (0x4E, 1 << 32),
            (0x47, 0), (0x06, 256 | (1 << 14) | (4 << 26) | (4 << 30) |
             (1 << 34) | (1 << 35)), (0x08, 0), (0x14, 0),
            (0x3B, 128 << 32), (0x45, 0), (0x1A, 1)])
    cases = []
    for row, (name, depth, split, fixed, prim) in enumerate(SCENES):
        y = row * 8
        submit([(0x40, (63 << 16) | (y << 32) | ((y + 7) << 48)),
                (0, prim | 16 | (256 if fixed else 0)),
                (2, 0x3E0000003D800000), (3, 0)])
        for pair in range(2):
            # All vertices have x <= 15. Both right bounds are outside them.
            if pair and split:
                submit([(0x40, (62 << 16) | (y << 32) | ((y + 7) << 48))])
            values = []
            for i in range(2 if prim == 6 else 3):
                x = pair * 8 + (7 if i == 1 else 0)
                yy = y + (7 if (prim == 6 and i == 1) or (prim != 6 and i == 2) else 0)
                z = 100 + (i if depth == 2 else pair if depth == 1 else 0)
                values += [(1, (0x3F8000FF << 32) | 0x80808080),
                           (5, x * 16 | ((yy * 16) << 16) | (z << 32))]
            submit(values)
            cases.append(dict(name=name, pair=pair, x=pair * 8 + 2, y=y + 2))
    for field in range(4):
        dump += b'\3' + regs + bytes([1, field & 1])
    return bytes(dump), bytes(gif), regs, cases


def make_elf(gif, regs):
    code = []

    def load32(reg, value):
        code.extend([0x3C000000 | (reg << 16) | (value >> 16),
                     0x34000000 | (reg << 21) | (reg << 16) | (value & 65535)])

    def load64(reg, value):
        code.append(0x34000000 | (reg << 16) | ((value >> 48) & 65535))
        for shift in [32, 16, 0]:
            code.extend([(reg << 16) | (reg << 11) | (16 << 6) | 0x38,
                         0x34000000 | (reg << 21) | (reg << 16) | ((value >> shift) & 65535)])

    load32(8, 0x12000000)
    for offset in [0, 0x10, 0x20, 0x70, 0x80, 0x90, 0xA0]:
        load64(9, struct.unpack_from('<Q', regs, offset)[0])
        code.append(0xFC000000 | (8 << 21) | (9 << 16) | offset)  # SD
    load32(8, 0x1000A000)
    for offset, value in [(0x10, 0x110000), (0x20, len(gif) // 16), (0, 0x101)]:
        load32(9, value)
        code.append(0xAC000000 | (8 << 21) | (9 << 16) | offset)  # SW
    # ExitThread leaves the scheduler idle while VSync captures complete.
    code.extend([0x24030023, 0x0000000C, 0x1000FFFF, 0])
    return elf(0x100000, [(0x100000, struct.pack('<' + 'I' * len(code), *code)),
                        (0x110000, gif)])


def observe(rgb, cases):
    values = []
    for case in cases:
        at = (case['y'] * 64 + case['x']) * 3
        values.append(dict(**case, rgb=rgb[at:at + 3].hex()))
    patches = [b''.join(rgb[(y * 64) * 3:(y * 64 + 16) * 3]
                        for y in range(row * 8, row * 8 + 8)) for row in [0, 1]]
    return dict(values=values, mixed_pair_patches_equal=patches[0] == patches[1])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', required=True, type=Path)
    parser.add_argument('--native', required=True, type=Path)
    parser.add_argument('--source', type=Path, default=ROOT/'tools/pcsx2-reference/source')
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    fixture = verify_source(args.source.resolve())
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    dump, gif, regs, cases = make_inputs()
    (out/'batch.gs.xz').write_bytes(lzma.compress(dump, preset=0))
    (out/'batch.elf').write_bytes(make_elf(gif, regs))
    (out/'gif.bin').write_bytes(gif)
    ini = out/'reference.ini'
    ini.write_text('[EmuCore/GS]\nScreenshotSize = 2\ndeinterlace_mode = 1\nlinear_present_mode = 0\n')
    command = [str(args.reference.resolve()), '-surfaceless', '-renderer', 'sw',
               '-swthreads', '0', '-noshadercache', '-ini', str(ini), '-loop', '1',
               '-dumpdir', str(out/'reference'), str(out/'batch.gs.xz')]
    with (out/'reference.log').open('w') as log:
        subprocess.run(command, stdout=log, stderr=log, check=True, timeout=60)
    reference = []
    files = sorted((out/'reference').glob('*.png'))
    assert len(files) == 3
    for path in files:
        width, height, rgb = read_png(path)
        assert (width, height) == (64, 64)
        observation = observe(rgb, cases)
        assert not observation['mixed_pair_patches_equal']
        for case in observation['values']:
            expected = '102030' if case['name'] in {'mixed-unsplit', 'varying-depth', 'fixed-uv'} else '405060'
            assert case['rgb'] == expected, case
        reference.append(dict(frame=path.name, sha256=sha(path), **observation))
    native = []
    for backend in ['cpu', 'gpu']:
        frames = out/backend
        frames.mkdir()
        command = [str(args.native.resolve()), str(out/'batch.elf'), '--ntsc',
                   '--frames', '4', '--frames-dir', str(frames), '--frame-every', '1']
        env = dict(os.environ, PS2_GS=backend, PS2_INTERP='1')
        with (out/(backend + '.log')).open('w') as log:
            subprocess.run(command, stdout=log, stderr=log, env=env, check=True, timeout=60)
        if backend == 'gpu':
            assert re.search(r'\[gpu\] [1-9][0-9]* submits, dispatches:',
                             (out/'gpu.log').read_text()), 'GPU was not active'
        files = sorted(frames.glob('*.ppm'))
        assert len(files) == 4
        for path in files:
            parts = path.read_bytes().split(b'\n', 3)
            assert parts[:3] == [b'P6', b'64 64', b'255'] and len(parts[3]) == 64 * 64 * 3
            observation = observe(parts[3], cases)
            assert observation['mixed_pair_patches_equal']
            for case in observation['values']:
                expected = '102030' if case['name'] in {'varying-depth', 'fixed-uv'} else '405060'
                assert case['rgb'] == expected, case
            native.append(dict(backend=backend, frame=path.name, sha256=sha(path), **observation))
    report = dict(reference=reference, native=native, source_files_verified=len(fixture['source_files']),
                  source_fixture_sha256=sha(ROOT/'tests/fixtures/gs-stream-source.json'),
                  reference_runner_sha256=sha(args.reference), native_runner_sha256=sha(args.native),
                  dump_sha256=hashlib.sha256(dump).hexdigest(), elf_sha256=sha(out/'batch.elf'),
                  gif_sha256=sha(out/'gif.bin'), gif_bytes=len(gif),
                  classification='ROM-free proxy ambiguity reproducer. The same two flat-depth primitives select different texels in the reference when an unused scissor edge splits its batch. CPU/GPU retain per-primitive behavior. Console correctness is not established.',
                  native_ee_mode='Interpreter executes the diagnostic ELF; this is not a compiled-game execution or speed test.',
                  hardware_accuracy_proven=False)
    (out/'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print('Reproduced scissor-dependent reference pixels in 3 frames; CPU/GPU each preserve 12 anchors in 4 frames')


if __name__ == '__main__':
    main()
