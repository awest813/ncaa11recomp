#!/usr/bin/env python3
"""Check the ROM-free batch diagnostic against a second, pinned GS model.

Reads physical GS VRAM without image/scanout transforms. The upstream replay
harness and its known compatibility filtering remain. Not console qualification.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

from build_libgpu2_reference import COMMIT, sha, verify
from gs_batch_precision_audit import make_inputs

# Standard GS PSMCT32 addressing, also used by upstream's behavioural probe.
# Does not call the production renderer's address function.
BLOCK = [[0,1,4,5,16,17,20,21], [2,3,6,7,18,19,22,23],
         [8,9,12,13,24,25,28,29], [10,11,14,15,26,27,30,31]]
COLUMN = [[0,1,4,5,8,9,12,13], [2,3,6,7,10,11,14,15],
          [16,17,20,21,24,25,28,29], [18,19,22,23,26,27,30,31],
          [32,33,36,37,40,41,44,45], [34,35,38,39,42,43,46,47],
          [48,49,52,53,56,57,60,61], [50,51,54,55,58,59,62,63]]


def address(x, y):
    return ((y//32+x//64)*2048 + BLOCK[y%32//8][x%64//8]*64
            + COLUMN[y%8][x%8])*4


def stream_records(dump):
    header_size = struct.unpack_from('<I', dump, 4)[0]
    state_size = struct.unpack_from('<I', dump, 12)[0]
    state_at = 8 + header_size
    assert struct.unpack_from('<I', dump, state_at)[0] == 8
    assert not any(dump[state_at+364:state_at+364+(4<<20)])
    at, records, count = state_at+state_size+8192, bytearray(), 0
    while at < len(dump):
        kind = dump[at]
        at += 1
        if kind == 0:
            path, size = dump[at], struct.unpack_from('<I', dump, at+1)[0]
            at += 5
            assert path <= 3 and size and size%16 == 0 and size <= len(dump)-at
            records += struct.pack('<BBHI', 0, path, 0, size//16) + dump[at:at+size]
            at += size
        elif kind == 1:
            assert at < len(dump) and dump[at] <= 1
            records += struct.pack('<BBHI', 1, dump[at], 0, 0)
            at += 1
        elif kind == 3:
            assert len(dump)-at >= 8192
            records += struct.pack('<BBHI', 2, 0, 0, 512) + dump[at:at+8192]
            at += 8192
        else:
            raise ValueError('Unexpected diagnostic record: '+str(kind))
        count += 1
    assert at == len(dump)
    return b'GSR1'+struct.pack('<I', count)+records


def audit(build, out):
    meta = json.loads((build/'build.json').read_text())
    assert meta['commit'] == COMMIT and meta['upstream_probe_passed']
    assert verify(Path(meta['source'])) == meta['source_sha256']
    runner = build/'gsreplay'
    assert sha(runner) == meta['runner_sha256']['gsreplay']
    out.mkdir(parents=True, exist_ok=False)
    dump, gif, _, cases = make_inputs()
    (out/'stream.bin').write_bytes(stream_records(dump))
    observations, snapshots, logs, commands = [], [], [], []
    for repeat in range(3):
        command = [str(runner), str(out), '-n', '-o', str(out/f'repeat{repeat}-')]
        commands.append(command)
        log = out/f'repeat{repeat}.log'
        with log.open('w') as output:
            subprocess.run(command, stdout=output, stderr=output, check=True, timeout=60)
        logs.append(log.read_text())
        assert 'skipped-regs=0 mtba-cleared=0 dialect-dropped=0' in logs[-1], 'Diagnostic required no compatibility filtering'
        files = list(out.glob(f'repeat{repeat}-*end.bin'))
        assert len(files) == 1 and files[0].stat().st_size == 4<<20
        vram = files[0].read_bytes()
        snapshots.append(sha(files[0]))
        values = []
        for case in cases:
            at = address(case['x'], case['y'])
            rgba = vram[at:at+4]
            expected = bytes.fromhex('10203080' if case['name'] == 'fixed-uv' else '40506080')
            assert rgba == expected, (case, rgba.hex())
            values.append(dict(**case, rgba=rgba.hex()))
        observations.append(values)
    assert len(set(snapshots)) == 1
    report = dict(commit=COMMIT, build_manifest_sha256=sha(build/'build.json'),
                  script_sha256=sha(Path(__file__)), runner_sha256=sha(runner),
                  commands=commands, logs=logs,
                  dump_sha256=hashlib.sha256(dump).hexdigest(),
                  gif_sha256=hashlib.sha256(gif).hexdigest(),
                  stream_sha256=sha(out/'stream.bin'), snapshots_sha256=snapshots,
                  observations=observations, zero_initial_vram=True,
                  anchors=36, passed=True, hardware_accuracy_proven=False,
                  production_renderer_changed=False,
                  scope='ROM-free constant-STQ diagnostic only. Original model harness/compatibility filters retained. Raw VRAM readback; no image transforms. Not a game accuracy/speed result.')
    (out/'report.json').write_text(json.dumps(report, indent=2)+'\n')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--build', required=True, type=Path)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    audit(args.build.resolve(), args.out.resolve())
    print('36 anchors repeat exactly; unused scissor/depth changes preserve the selected texel')


if __name__ == '__main__':
    main()
