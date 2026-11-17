#!/usr/bin/env python3
"""Compare Q precision boundaries across native CPU/GPU and two GS models.

Synthetic GIF DMA input only; no game data. Results are observations, not an
assertion that either model describes hardware exactly. Native EE is interpreted
solely to submit the diagnostic GIF, not to qualify compiled-game execution.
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

from build_gs_stream_reference import verify_source as verify_pcsx2
from build_libgpu2_reference import sha, verify as verify_model
from gs_batch_precision_audit import make_inputs, make_elf
from gs_model_precision_audit import address, stream_records
from gs_reference_smoke import read_png
from gs_stq_reference import packet
from spu2_game_audio_audit import compress_file

Q_BITS = [0x3F7FFF00, 0x3F800000, 0x3F800001, 0x3F8000FF,
          0x3F800100, 0x3F8001FF, 0x3F800200, 0x3F800300]


def inputs():
    template, _, regs, _ = make_inputs()
    at = 8 + struct.unpack_from('<I', template, 4)[0] + struct.unpack_from('<I', template, 12)[0] + 8192
    dump, gif, cases = bytearray(template[:at]), bytearray(), []

    def submit(values):
        record = packet(values)
        dump.extend(record)
        gif.extend(record[6:])

    submit([(0x50, (256 << 32) | (1 << 48)), (0x51, 0),
            (0x52, 16 | (16 << 32)), (0x53, 0)])
    image = struct.pack('<QQ', 64 | (1 << 15) | (2 << 58), 0)
    image += b''.join(struct.pack('<I', 0x80302010 if x == 0 else 0x80605040)
                      for y in range(16) for x in range(16))
    dump.extend(struct.pack('<BBI', 0, 2, len(image)) + image)
    gif.extend(image)
    submit([(0x46, 1), (0x18, 0), (0x4C, 1 << 16), (0x4E, 1 << 32),
            (0x47, 0), (0x06, 256 | (1 << 14) | (4 << 26) | (4 << 30) |
             (1 << 34) | (1 << 35)), (0x08, 0), (0x14, 0),
            (0x3B, 128 << 32), (0x45, 0), (0x1A, 1)])
    for row, q in enumerate(Q_BITS):
        for column, name in enumerate(['flat-triangle', 'varying-depth-triangle', 'sprite', 'fixed-uv']):
            x0, y0 = column*8, row*8
            prim = 6 if name == 'sprite' else 3
            # Every case has its own scissor and hence its own reference batch.
            # These bounds contain all vertices and change no tested coverage.
            values = [(0x40, x0 | ((x0+7) << 16) | (y0 << 32) | ((y0+7) << 48)),
                      (0, prim | 16 | (256 if name == 'fixed-uv' else 0)),
                      (2, 0x3E0000003D800000), (3, 0)]
            for i in range(2 if prim == 6 else 3):
                x = x0 + (7 if i == 1 else 0)
                y = y0 + (7 if i == 2 or (prim == 6 and i == 1) else 0)
                z = 100 + (i if name == 'varying-depth-triangle' else 0)
                values += [(1, (q << 32) | 0x80808080),
                           (5, x*16 | ((y*16) << 16) | (z << 32))]
            submit(values)
            cases.append(dict(q_bits=f'{q:08x}', primitive=name, x=x0+2, y=y0+2))
    for field in range(4):
        dump.extend(b'\3' + regs + bytes([1, field & 1]))
    return bytes(dump), bytes(gif), regs, cases


def observations(rgb, cases):
    values = []
    for case in cases:
        at = (case['y']*64 + case['x'])*3
        color = rgb[at:at+3].hex()
        assert color in {'102030', '405060'}, (case, color)
        if case['primitive'] == 'fixed-uv':
            assert color == '102030'
        values.append(dict(**case, rgb=color))
    return values


def audit(args):
    verify_pcsx2(args.source)
    meta = json.loads((args.model_build/'build.json').read_text())
    assert verify_model(Path(meta['source'])) == meta['source_sha256']
    model = args.model_build/'gsreplay'
    assert sha(model) == meta['runner_sha256']['gsreplay']
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    dump, gif, regs, cases = inputs()
    (out/'boundary.gs.xz').write_bytes(lzma.compress(dump, preset=0))
    (out/'boundary.elf').write_bytes(make_elf(gif, regs))
    (out/'stream.bin').write_bytes(stream_records(dump))
    ini = out/'reference.ini'
    ini.write_text('[EmuCore/GS]\nScreenshotSize = 2\ndeinterlace_mode = 1\nlinear_present_mode = 0\n')
    commands, results = [], {}

    def run(command, name, env=None):
        commands.append(command)
        with (out/(name+'.log')).open('w') as log:
            subprocess.run(command, env=env, stdout=log, stderr=log, check=True, timeout=60)

    run([str(args.reference), '-surfaceless', '-renderer', 'sw', '-swthreads', '0',
         '-noshadercache', '-ini', str(ini), '-loop', '1', '-dumpdir', str(out/'reference'),
         str(out/'boundary.gs.xz')], 'reference')
    ref = []
    files = sorted((out/'reference').glob('*.png'))
    assert len(files) == 3
    for p in files:
        w, h, rgb = read_png(p)
        assert (w,h) == (64,64)
        ref.append(observations(rgb, cases))
    assert all(v == ref[0] for v in ref)
    results['pcsx2'] = ref[0]
    for backend in ['cpu', 'gpu']:
        frames = out/backend
        frames.mkdir()
        run([str(args.native), str(out/'boundary.elf'), '--ntsc', '--frames', '4',
             '--frames-dir', str(frames), '--frame-every', '1'], backend,
            dict(os.environ, PS2_GS=backend, PS2_INTERP='1'))
        if backend == 'gpu':
            assert re.search(r'\[gpu\] [1-9][0-9]* submits, dispatches:', (out/'gpu.log').read_text())
        rows = []
        files = sorted(frames.glob('*.ppm'))
        assert len(files) == 4
        for p in files:
            parts = p.read_bytes().split(b'\n',3)
            assert parts[:3] == [b'P6',b'64 64',b'255'] and len(parts[3]) == 64*64*3
            rows.append(observations(parts[3],cases))
        assert all(v == rows[0] for v in rows)
        results[backend] = rows[0]
    run([str(model), str(out), '-n'], 'model')
    assert 'skipped-regs=0 mtba-cleared=0 dialect-dropped=0' in (out/'model.log').read_text()
    snapshots = list(out.glob('snap*end.bin'))
    assert len(snapshots) == 1 and snapshots[0].stat().st_size == 4<<20
    vram = snapshots[0].read_bytes()
    rgb = b''.join(vram[address(x,y):address(x,y)+3] for y in range(64) for x in range(64))
    results['libgpu2'] = observations(rgb, cases)
    matrix = [dict(**case, **{name: rows[i]['rgb'] for name,rows in results.items()})
              for i,case in enumerate(cases)]
    report = dict(commands=commands, observations=results, matrix=matrix,
                  script_sha256=sha(Path(__file__)), native_runner_sha256=sha(args.native),
                  reference_runner_sha256=sha(args.reference), model_runner_sha256=sha(model),
                  model_build_manifest_sha256=sha(args.model_build/'build.json'),
                  dump_sha256=hashlib.sha256(dump).hexdigest(), gif_sha256=hashlib.sha256(gif).hexdigest(),
                  snapshot_sha256=sha(snapshots[0]),
                  native_cpu_gpu_equal=results['cpu']==results['gpu'],
                  hardware_accuracy_proven=False, production_renderer_changed=False,
                  scope='32 Q-boundary anchors per backend/model. Native4 fields, PCSX2 three images, model raw VRAM. ROM-free, diagnostic EE interpreted, no game/speed/console qualification.')
    (out/'report.json').write_text(json.dumps(report,indent=2)+'\n')
    compress_file(snapshots[0])
    assert report['native_cpu_gpu_equal'], 'CPU/GPU mismatch; observations retained in report.json'
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--reference', required=True, type=Path)
    parser.add_argument('--native', required=True, type=Path)
    parser.add_argument('--model-build', required=True, type=Path)
    parser.add_argument('--source', default=Path(__file__).resolve().parents[1]/'tools/pcsx2-reference/source', type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    for name,value in vars(args).items():
        if isinstance(value,Path):setattr(args,name,value.resolve())
    result = audit(args)
    print(json.dumps(result['matrix'],indent=2))


if __name__ == '__main__':
    main()
