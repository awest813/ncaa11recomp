#!/usr/bin/env python3
"""Verify rational fractional-color texture-function anchors in PCSX2 GSRunner."""
import argparse
import hashlib
import json
import lzma
from pathlib import Path
import struct
import subprocess
from gs_reference_smoke import make_dump, read_png
from gs_stq_reference import packet

# At barycentric weights(5/8,1/4,1/8), Gouraud RGBA is
# (64.5,18,119.5,64.5). Flat shading uses the last vertex(66,21,118,66).
# These hand-calculated RGBA anchors preserve 8.7 color before texture multiply.
EXPECTED = [
    [[(0x40EE2380, 0x80EE2380), (0x40FFFFFF, 0xFFFFFFFF), (0x40FF63C0, 0xFFFF63C0), (0x40FF63C0, 0xFFFF63C0)],
     [(0x40EE2380, 0x40EE2380), (0x40FFFFFF, 0x80FFFFFF), (0x40FF63C0, 0xC0FF63C0), (0x40FF63C0, 0x80FF63C0)]],
    [[(0x42EB2983, 0x83EB2983), (0x42FFFFFF, 0xFFFFFFFF), (0x42FF6BC5, 0xFFFF6BC5), (0x42FF6BC5, 0xFFFF6BC5)],
     [(0x42EB2983, 0x42EB2983), (0x42FFFFFF, 0x80FFFFFF), (0x42FF6BC5, 0xC2FF6BC5), (0x42FF6BC5, 0x80FF6BC5)]]]


def make_cases():
    return [dict(flat=flat, texture=texture, tfx=tfx, tcc=tcc, alpha_test=test, reverse=reverse)
            for flat in range(2) for texture in range(2) for tfx in range(4)
            for tcc in range(2) for test in range(2) for reverse in range(2)]


def make_texfunc_dump():
    entries = make_cases()
    source = make_dump()
    n = struct.unpack_from('<I', source, 4)[0]
    size = struct.unpack_from('<I', source, 12)[0]
    at = 8 + n + size
    regs = bytearray(source[at:at + 8192])
    # Fixed unity presentation alpha keeps these framebuffer RGB anchors raw.
    struct.pack_into('<Q', regs, 0, 1 | (1 << 5) | (1 << 7) | (255 << 8))
    struct.pack_into('<Q', regs, 0x70, 2 << 9)
    struct.pack_into('<Q', regs, 0x80, 632 | (25 << 12) | (3 << 23) | (511 << 32) | (63 << 44))
    output = bytearray(source[:at] + regs)
    for texture, color in enumerate([0xFFFFFFFF, 0x80FFFFFF]):
        output += packet([(0x50, ((512 + texture) << 32) | (1 << 48)), (0x51, 0),
                          (0x52, 1 | (1 << 32)), (0x53, 0)])
        image = struct.pack('<QQ', 1 | (1 << 15) | (2 << 58), 0) + struct.pack('<4I', color, 0, 0, 0)
        output += struct.pack('<BBI', 0, 2, len(image)) + image
    output += packet([(0x1A, 1), (0x46, 1), (0x18, (32768 << 32) | 32768),
                      (0x4C, 2 << 16), (0x4E, 1 << 32), (0x14, 0), (3, 0), (0x45, 0)])
    rgba = [0x40781140, 0x41771341, 0x42761542]
    for index, entry in enumerate(entries):
        x, y = (index % 16) * 8, (index // 16) * 8
        tex0 = (512 + entry['texture']) | (1 << 14) | (entry['tcc'] << 34) | (entry['tfx'] << 35)
        test = (1 | (6 << 1) | (127 << 4)) if entry['alpha_test'] else 0
        values = [(0x40, x | ((x + 7) << 16) | (y << 32) | ((y + 7) << 48)),
                  (0x06, tex0), (0x47, test), (0, 3 | 16 | 256 | (0 if entry['flat'] else 8))]
        # Translate the rational sample(16,8) to the cell anchor(2,2).
        xs, ys = [x - 14, x + 50, x - 14], [y - 6, y - 6, y + 58]
        order = [1, 0, 2] if entry['reverse'] else [0, 1, 2]
        for i in order:
            values += [(1, (0x3F800000 << 32) | rgba[i]),
                       (5, (32768 + xs[i] * 16) | ((32768 + ys[i] * 16) << 16))]
        output += packet(values)
        expected = EXPECTED[entry['flat']][entry['texture']][entry['tfx']][entry['tcc']]
        if entry['alpha_test'] and expected >> 24 <= 127:
            expected = 0
        entry.update(x=x + 2, y=y + 2, expected=expected)
    for i in range(4):
        output += b'\3' + regs + bytes([1, i & 1])
    return output, entries


def check(runner, workdir):
    runner = runner.resolve(strict=True)
    workdir = workdir.resolve()
    workdir.mkdir(parents=True, exist_ok=False)
    data, entries = make_texfunc_dump()
    source = workdir / 'texfunc.gs.xz'
    with lzma.open(source, 'wb') as stream:
        stream.write(data)
    ini = workdir / 'reference.ini'
    ini.write_text('[EmuCore/GS]\nScreenshotSize = 2\ndeinterlace_mode = 1\nlinear_present_mode = 0\n')
    command = [str(runner), '-surfaceless', '-renderer', 'sw', '-swthreads', '0', '-noshadercache',
               '-ini', str(ini), '-loop', '1', '-dumpdir', str(workdir / 'output'), str(source)]
    with (workdir / 'replay.log').open('w') as log:
        result = subprocess.run(command, stdout=log, stderr=log, timeout=60)
    files = sorted((workdir / 'output').glob('*.png'))
    if result.returncode or [p.name for p in files] != ['texfunc_frame00001.png', 'texfunc_frame00002.png', 'texfunc_frame00003.png']:
        raise ValueError('Failed or incomplete reference replay')
    for path in files:
        width, height, rgb = read_png(path)
        if (width, height) != (128, 64):
            raise ValueError('Wrong reference dimensions')
        for entry in entries:
            at = (entry['y'] * width + entry['x']) * 3
            actual = int.from_bytes(rgb[at:at + 3], 'little')
            if actual != entry['expected'] & 0xFFFFFF:
                raise ValueError('Reference disagrees with rational anchor: ' + str(entry) + ' actual=' + hex(actual))
    report = dict(command=command, cases=entries, frames=3, source_sha256=hashlib.sha256(data).hexdigest(),
                  runner_sha256=hashlib.sha256(runner.read_bytes()).hexdigest(),
                  alpha_scope='Stored alpha follows independent fixed-point arithmetic; RGB and alpha-test outcomes are checked by actual GS replay. Presentation PNG alpha is not framebuffer alpha.',
                  hardware_accuracy_proven=False)
    (workdir / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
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
    print('Verified %d rational texture-function anchors in three frames' % len(report['cases']))
