#!/usr/bin/env python3
"""Generate independent, ROM-free mip/filter anchors with PCSX2 GSRunner."""
import argparse
import hashlib
import json
import lzma
from pathlib import Path
import struct
import subprocess
from gs_reference_smoke import make_dump, read_png
from gs_stq_reference import packet


def cases():
    configs = [(mode, k, 1, 0, 1.0, 1) for mode in range(2, 6)
               for k in [-16, 0, 7, 8, 9, 16, 24, 40, 80, 96, 112]]
    configs += [(5, 0, 0, level, q, 1) for level in range(4) for q in [2.0, .5, .25, .125]]
    configs += [(mode, 16, 1, 0, 1.0, mag) for mode in [0, 1] for mag in [0, 1]]
    configs += [(5, 0, 0, level, q, 1) for level in range(4)
                for q in [.3, .7, .013, 1.75, -.3, .0197, .037, .11]]
    configs = [(*c, 6) for c in configs]
    configs += [(mode, k, 1, 0, .37, 1, mxl) for mode in range(2, 6)
                for mxl in range(4) for k in [8, 40]]
    configs += [(5, 0, 0, level, 0.0, 1, 6) for level in range(4)]
    result = []
    for fixed in range(2):
        for mode, k, lcm, level, q, mag, mxl in configs:
            index = len(result)
            wrap = (index // 8) % 4
            clamp = wrap | (wrap << 2) | (1 << 4) | (6 << 14) | (2 << 24) | (7 << 34)
            tex1 = lcm | (mxl << 2) | (mag << 5) | (mode << 6) | (level << 19) | ((k & 4095) << 32)
            result.append(dict(tex1=tex1, q_bits=struct.unpack('<I', struct.pack('<f', q))[0],
                               clamp=clamp, fixed=fixed, x=(index % 16) * 8 + 2, y=(index // 16) * 8 + 2))
    return result


def texel(level, x, y):
    return ((level * 29 + x * 17 + y * 7) & 255) | (((level * 11 + x * 3 + y * 31) & 255) << 8) | (((level * 41 + x * 13 + y * 5) & 255) << 16) | (128 << 24)


def make_mip_dump():
    entries = cases()
    height = ((len(entries) + 15) // 16) * 8
    source = make_dump()
    n = struct.unpack_from('<I', source, 4)[0]
    size = struct.unpack_from('<I', source, 12)[0]
    at = 8 + n + size
    regs = bytearray(source[at:at + 8192])
    # Fixed unity presentation alpha keeps these framebuffer RGB anchors raw.
    struct.pack_into('<Q', regs, 0, 1 | (1 << 5) | (1 << 7) | (255 << 8))
    struct.pack_into('<Q', regs, 0x70, 2 << 9)
    struct.pack_into('<Q', regs, 0x80, 632 | (25 << 12) | (3 << 23) | (511 << 32) | ((height - 1) << 44))
    output = bytearray(source[:at] + regs)
    for level in range(7):
        width = 64 >> level
        bp = 256 * (level + 2)
        output += packet([(0x50, (bp << 32) | (1 << 48)), (0x51, 0),
                          (0x52, width | (width << 32)), (0x53, 0)])
        pixels = b''.join(struct.pack('<I', texel(level, x, y)) for y in range(width) for x in range(width))
        pixels += bytes((-len(pixels)) % 16)
        image = struct.pack('<QQ', len(pixels) // 16 | (1 << 15) | (2 << 58), 0) + pixels
        output += struct.pack('<BBI', 0, 2, len(image)) + image
    first = sum((256 * (i + 3) | (1 << 14)) << (20 * i) for i in range(3))
    second = sum((256 * (i + 6) | (1 << 14)) << (20 * i) for i in range(3))
    output += packet([(0x1A, 1), (0x46, 1), (0x18, 0), (0x4C, 2 << 16), (0x4E, 1 << 32),
                      (0x47, 0), (0x06, 512 | (1 << 14) | (6 << 26) | (6 << 30) | (1 << 34) | (1 << 35)),
                      (0x34, first), (0x36, second), (0x45, 0)])
    for entry in entries:
        x, y = entry['x'] - 2, entry['y'] - 2
        q = struct.unpack('<f', struct.pack('<I', entry['q_bits']))[0]
        st = struct.unpack('<Q', struct.pack('<ff', 3.75 * q / 64, 6.25 * q / 64))[0]
        values = [(0x40, x | ((x + 7) << 16) | (y << 32) | ((y + 7) << 48)),
                  (0x14, entry['tex1']), (0x08, entry['clamp']),
                  (0, 6 | 16 | (entry['fixed'] << 8)), (1, (entry['q_bits'] << 32) | 0x80808080),
                  (2, st), (3, 60 | (100 << 16)), (5, (x * 16) | ((y * 16) << 16)),
                  (5, ((x + 6) * 16) | (((y + 6) * 16) << 16))]
        output += packet(values)
    for i in range(4):
        output += b'\3' + regs + bytes([1, i & 1])
    return output, entries


def check(runner, workdir):
    runner = runner.resolve(strict=True)
    workdir = workdir.resolve()
    workdir.mkdir(parents=True, exist_ok=False)
    data, entries = make_mip_dump()
    source = workdir / 'mipmap.gs.xz'
    with lzma.open(source, 'wb') as stream:
        stream.write(data)
    ini = workdir / 'reference.ini'
    ini.write_text('[EmuCore/GS]\nScreenshotSize = 2\ndeinterlace_mode = 1\nlinear_present_mode = 0\n')
    command = [str(runner), '-surfaceless', '-renderer', 'sw', '-swthreads', '0', '-noshadercache',
               '-ini', str(ini), '-loop', '1', '-dumpdir', str(workdir / 'output'), str(source)]
    with (workdir / 'replay.log').open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=log, timeout=60)
    if result.returncode:
        raise ValueError('Reference replay failed')
    files = sorted((workdir / 'output').glob('*.png'))
    if [p.name for p in files] != ['mipmap_frame00001.png', 'mipmap_frame00002.png', 'mipmap_frame00003.png']:
        raise ValueError('Missing or unexpected reference output')
    for path in files:
        width, height, rgb = read_png(path)
        if (width, height) != (128, ((len(entries) + 15) // 16) * 8):
            raise ValueError('Wrong reference dimensions')
        for entry in entries:
            # The pinned SW constant-LOD path leaves the blue fraction zero in
            # SIMD lanes2/3. Use lane1, selected by the confirmed source-level
            # invariant rather than by comparison with the native output.
            at = (entry['y'] * width + entry['x'] - 1) * 3
            value = int.from_bytes(rgb[at:at + 3], 'little') | 0x80000000
            if 'expected' in entry and entry['expected'] != value:
                raise ValueError('Unstable reference anchor')
            entry['expected'] = value
            entry['reference_x'] = entry['x'] - 1
            lane_at = (entry['y'] * width + entry['x']) * 3
            entry['lane2_rgb'] = list(rgb[lane_at:lane_at + 3])
            if entry['lane2_rgb'][:2] != list((value & 0xFFFF).to_bytes(2, 'little')):
                raise ValueError('Unexpected non-blue reference lane discrepancy')
    report = dict(command=command, cases=entries, source_sha256=hashlib.sha256(data).hexdigest(),
                  runner_sha256=hashlib.sha256(runner.read_bytes()).hexdigest(), frames=3,
                  hardware_accuracy_proven=False,
                  reference_limitation='PCSX2 v2.8.2 SW constant-LOD blue fractions vanish in two SIMD lanes. Anchors use lane1; native constant-coordinate pixels must remain spatially uniform. No native workaround for the reference defect.',
                  spatial_lane_disagreements=sum(e['lane2_rgb'] != list((e['expected'] & 0xFFFFFF).to_bytes(3, 'little')) for e in entries))
    (workdir / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    lines = ['// Independent PCSX2 v2.8.2 software anchors; see gs-mipmap-reference.json.',
             'constexpr MipCase kMipCases[] = {']
    for e in entries:
        lines.append('    {0x%Xull, 0x%Xu, 0x%Xull, %du, %du, %du, 0x%Xu},' %
                     (e['tex1'], e['q_bits'], e['clamp'], e['fixed'], e['x'], e['y'], e['expected']))
    lines.append('};')
    (workdir / 'gs_mipmap_golden.hpp').write_text('\n'.join(lines) + '\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner', required=True, type=Path)
    parser.add_argument('--workdir', required=True, type=Path)
    args = parser.parse_args()
    try:
        report = check(args.runner, args.workdir)
    except (OSError, ValueError, subprocess.TimeoutExpired) as error:
        parser.exit(1, str(error) + '\n')
    print('Verified %d stable mip/filter anchors across three independent frames' % len(report['cases']))
