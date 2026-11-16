#!/usr/bin/env python3
"""Check ROM-free STQ texel boundaries with an external PCSX2 GSRunner.

The 24 scenes share the public runtime regression inputs, not its algorithm.
Q just above 1 selects texel zero in full precision, and texel one when the GS
truncates its bottom eight Q bits. Controls cover varying depth and fixed UVs.
This is an emulator proxy, not hardware qualification.
"""
import argparse
import hashlib
import json
import lzma
from pathlib import Path
import struct
import subprocess

from gs_reference_smoke import make_dump, read_png


def packet(values):
    data = struct.pack('<QQ', len(values) | (1 << 15) | (1 << 60), 14)
    data += b''.join(struct.pack('<QQ', value, reg) for reg, value in values)
    return struct.pack('<BBI', 0, 2, len(data)) + data


def make_precision_dump():
    source = make_dump()
    header_size = struct.unpack_from('<I', source, 4)[0]
    state_size = struct.unpack_from('<I', source, 12)[0]
    regs_at = 8 + header_size + state_size
    regs = source[regs_at:regs_at + 8192]
    output = bytearray(source[:regs_at + 8192])
    # Upload a 16x16 PSMCT32 texture: first column differs from the others.
    output += packet([(0x50, (256 << 32) | (1 << 48)), (0x51, 0),
                      (0x52, 16 | (16 << 32)), (0x53, 0)])
    image = struct.pack('<QQ', 64 | (1 << 15) | (2 << 58), 0)
    image += b''.join(struct.pack('<I', 0x80302010 if x == 0 else 0x80605040)
                      for y in range(16) for x in range(16))
    output += struct.pack('<BBI', 0, 2, len(image)) + image
    output += packet([
        (0x46, 1), (0x18, 0), (0x4C, 1 << 16), (0x4E, 1 << 32), (0x47, 0),
        (0x06, 256 | (1 << 14) | (4 << 26) | (4 << 30) | (1 << 34) | (1 << 35)),
        (0x08, 0), (0x14, 0), (0x3B, 128 << 32), (0x45, 0)])
    cases = []
    for prim in [3, 4, 5, 6]:
        for mode in range(2):
            for control in range(3):
                index = len(cases)
                x0, y0 = (index % 8) * 8, (index // 8) * 8
                attrs = 16 | (256 if control == 2 else 0)
                # Separate scissors also flush reference batches, so the
                # varying-depth control cannot inherit a flat batch's policy.
                values = [
                    (0x40, x0 | ((x0 + 7) << 16) | (y0 << 32) | ((y0 + 7) << 48)),
                    (0x1A, 0 if mode else 1), (0x1B, attrs),
                    (0, prim | (0 if mode else attrs)),
                    (2, 0x3E0000003D800000), (3, 0)]
                for i in range(2 if prim == 6 else 3):
                    q = 0x3F000000 if prim == 6 and i == 0 else 0x3F8000FF
                    x = x0 + (6 if i == 1 else 0)
                    y = y0 + (6 if (prim == 6 and i == 1) or (prim != 6 and i == 2) else 0)
                    z = 100 + (i if control == 1 else 0)
                    values += [(1, (q << 32) | 0x80808080),
                               (5, (x * 16) | ((y * 16) << 16) | (z << 32))]
                output += packet(values)
                expected = 0x80302010 if control == 2 or (control == 1 and prim != 6) else 0x80605040
                cases.append(dict(prim=prim, mode=mode, control=control,
                                  x=x0 + 2, y=y0 + 2, expected=expected))
    for i in range(4):
        output += b'\3' + regs + bytes([1, i & 1])
    return output, cases


def check(runner, workdir):
    runner = runner.resolve(strict=True)
    workdir = workdir.resolve()
    workdir.mkdir(parents=True, exist_ok=False)
    data, cases = make_precision_dump()
    source = workdir / 'precision.gs.xz'
    with lzma.open(source, 'wb') as stream:
        stream.write(data)
    ini = workdir / 'reference.ini'
    ini.write_text('[EmuCore/GS]\nScreenshotSize = 2\ndeinterlace_mode = 1\nlinear_present_mode = 0\n')
    command = [str(runner), '-surfaceless', '-renderer', 'sw', '-swthreads', '0',
               '-noshadercache', '-ini', str(ini), '-loop', '1',
               '-dumpdir', str(workdir / 'output'), str(source)]
    with (workdir / 'replay.log').open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=log, timeout=60)
    if result.returncode:
        raise ValueError('Reference replay failed; see ' + str(workdir / 'replay.log'))
    files = sorted((workdir / 'output').glob('*.png'))
    if [p.name for p in files] != ['precision_frame00001.png', 'precision_frame00002.png', 'precision_frame00003.png']:
        raise ValueError('Missing or unexpected reference output')
    for path in files:
        width, height, rgb = read_png(path)
        if (width, height) != (64, 64):
            raise ValueError('Wrong reference dimensions')
        for case in cases:
            at = (case['y'] * width + case['x']) * 3
            actual = int.from_bytes(rgb[at:at + 3], 'little')
            if actual != case['expected'] & 0xFFFFFF:
                raise ValueError('Reference pixel differs: ' + str(case))
            case['actual_rgb'] = actual
    report = dict(command=command, runner_sha256=hashlib.sha256(runner.read_bytes()).hexdigest(),
                  dump_sha256=hashlib.sha256(data).hexdigest(), cases=cases, frames=len(files),
                  passed=True, hardware_accuracy_proven=False)
    (workdir / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner', required=True, type=Path)
    parser.add_argument('--workdir', required=True, type=Path)
    args = parser.parse_args()
    try:
        check(args.runner, args.workdir)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, str(error) + '\n')
    print('All 24 STQ reference cases pass in each of 3 frames')


if __name__ == '__main__':
    main()
