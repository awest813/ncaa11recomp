#!/usr/bin/env python3
"""Run a bounded native gameplay probe and retain its inputs, log and checkpoint.

All output is local. A progressing probe is evidence for its observed route,
not proof that a whole mode is playable. Requires a formatted 8 MB card and a
native runner with GPU access. Button offsets are relative to a loaded state.
"""
import argparse
import gzip
import hashlib
import json
from pathlib import Path
import re
import subprocess
import shutil
import tempfile
import os
import sys
import time
import zlib


def sha256(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1048576), b''):
        digest.update(chunk)
    return digest.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runner', type=Path, required=True)
    parser.add_argument('--elf', type=Path, required=True)
    parser.add_argument('--disc', type=Path, required=True)
    parser.add_argument('--card', type=Path, required=True)
    parser.add_argument('--state', type=Path)
    parser.add_argument('--out', type=Path, required=True, help='Output directory for this probe')
    parser.add_argument('--frames', type=int, required=True)
    parser.add_argument('--frame-every', type=int, default=300)
    parser.add_argument('--press', action='append', default=[])
    parser.add_argument('--axis', action='append', default=[])
    parser.add_argument('--record-vu', type=Path, help='Record newly encountered VU1 programs for AOT compilation')
    parser.add_argument('--record-vu0', type=Path, help='Record VU0 microcode and summarize calls and executed instructions')
    parser.add_argument('--widescreen', action='store_true', help='Use 16:9 presentation when booting or loading older snapshots')
    parser.add_argument('--compact-state', action='store_true', help='Keep the output checkpoint as verified lossless gzip')
    parser.add_argument('--strict-ee', action='store_true', help='Disable EE interpreter fallback; VU/IOP coverage is separate')
    args = parser.parse_args()
    if args.frames <= 60 or args.frame_every <= 0:
        parser.error('frames must exceed 60 and frame-every must be positive')
    for name in ('runner', 'elf', 'disc', 'card', 'state'):
        value = getattr(args, name)
        if value is not None:
            value = value.resolve()
            if name == 'state' and not value.is_file() and Path(str(value) + '.gz').is_file():
                value = Path(str(value) + '.gz')
            if not value.is_file():
                parser.error(f'{name} is not a file: {value}')
            setattr(args, name, value)
    with args.disc.open('rb') as stream:
        stream.seek(16 * 2048 + 1)
        if stream.read(5) != b'CD001':
            parser.error('disc does not contain an ISO9660 primary volume descriptor')
    with args.card.open('rb') as stream:
        if args.card.stat().st_size != 8650752 or stream.read(28) != b'Sony PS2 Memory Card Format ':
            parser.error('card is not a formatted 8 MB PS2 memory card image')
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any((out / name).exists() for name in ('checkpoint.state', 'checkpoint.state.gz')):
        parser.error('output already contains a checkpoint; use a new probe directory')
    shots = out / 'frames'
    shots.mkdir(exist_ok=True)
    command = [str(args.runner), str(args.elf), '--disc', str(args.disc), '--ntsc',
               '--memcard', str(args.card), '--frames', str(args.frames),
               '--save-state', f'{args.frames - 60}:{out / "checkpoint.state"}',
               '--frames-dir', str(shots), '--frame-every', str(args.frame_every),
               '--misses', str(out / 'misses.txt')]
    if args.state:
        command += ['--load-state', str(args.state)]
    if args.widescreen:
        command += ['--widescreen']
    for flag, values in [('--press', args.press), ('--axis', args.axis)]:
        for value in values:
            command += [flag, value]
    env = os.environ.copy()
    recorded_env = {key: env[key] for key in (
        'PS2_GS', 'PS2_GS_COMPARE', 'PS2_SCALE', 'PS2_DECODE', 'PS2_DECODE_THREADS',
        'PS2_GPU_PROFILE', 'PS2_TIME', 'PS2_WATCH', 'PS2_VU_RECORD', 'PS2_VU0_RECORD', 'PS2_DUMP',
        'PS2_TEMPLATE_STATS', 'PS2_NO_TEMPLATES', 'PS2_WINDOW_FULL',
        'PS2_DUMP_AUDIO', 'PS2_SPU2_LEVELS', 'PS2_SPU2_COUNT', 'PS2_SPU2_MUTE'
    ) if key in env}
    recorded_env['PS2_INTERP'] = '0' if args.strict_ee else '1'
    if args.record_vu:
        args.record_vu = args.record_vu.resolve()
        args.record_vu.mkdir(parents=True, exist_ok=True)
        recorded_env['PS2_VU_RECORD'] = str(args.record_vu)
    if args.record_vu0:
        recorded_env['PS2_VU0_RECORD'] = str(args.record_vu0.resolve())
    env.update(recorded_env)
    fingerprints = {}
    for name, path in [('runner_sha256', args.runner), ('elf_sha256', args.elf), ('card_before_sha256', args.card)]:
        with path.open('rb') as source:
            fingerprints[name] = sha256(source)
    started = time.monotonic()
    with tempfile.TemporaryDirectory(prefix='ps2-probe-state-') as stage:
        if args.state and args.state.suffix == '.gz':
            staged = Path(stage) / 'input.state'
            try:
                with gzip.open(args.state, 'rb') as source, staged.open('wb') as target:
                    shutil.copyfileobj(source, target)
            except (OSError, EOFError, zlib.error) as error:
                parser.error(f'cannot decompress snapshot: {error}')
            command[command.index('--load-state') + 1] = str(staged)
        with (out / 'run.log').open('w') as log:
            result = subprocess.run(command, env=env, stdout=log, stderr=subprocess.STDOUT)
    log = (out / 'run.log').read_text(errors='replace')
    stop = re.search(r'\[ee\] stopped after (\d+) frames, .*: (.*)', log)
    loaded = re.search(r'\[state\] loaded frame (\d+)', log)
    saved = re.search(r'\[state\] saved frame (\d+) to ', log)
    initial = int(loaded[1]) if loaded else 0
    final = int(stop[1]) if stop else None
    reason = stop[2] if stop else 'missing stop record'
    checkpoint_frame = int(saved[1]) if saved else None
    checkpoint = out / 'checkpoint.state'
    passed = (result.returncode == 0 and reason == 'frame limit reached'
              and final == initial + args.frames and checkpoint.is_file()
              and checkpoint_frame == initial + args.frames - 60)
    report = dict(command=command, environment=recorded_env,
                  source_state=str(args.state) if args.state else None,
                  seconds=round(time.monotonic() - started, 3),
                  returncode=result.returncode, initial_frame=initial,
                  final_frame=final, reason=reason, passed=passed,
                  checkpoint_frame=checkpoint_frame,
                  checkpoint=str(checkpoint), card=str(args.card))
    report.update(fingerprints)
    if args.card.is_file():
        with args.card.open('rb') as source:
            report['card_after_sha256'] = sha256(source)
    if args.compact_state and checkpoint.is_file():
        archive = Path(str(checkpoint) + '.gz')
        staged = Path(str(archive) + '.tmp')
        try:
            with checkpoint.open('rb') as source, staged.open('wb') as target:
                with gzip.GzipFile(filename=checkpoint.name, fileobj=target, mode='wb', compresslevel=1) as packed:
                    shutil.copyfileobj(source, packed)
                target.flush()
                os.fsync(target.fileno())
            with checkpoint.open('rb') as source, gzip.open(staged, 'rb') as restored:
                digest = sha256(source)
                if sha256(restored) != digest:
                    raise RuntimeError('compressed checkpoint did not verify')
            os.replace(staged, archive)
            report.update(checkpoint=str(archive), checkpoint_original=str(checkpoint),
                          checkpoint_compression='gzip', checkpoint_sha256=digest)
            checkpoint.unlink()
        finally:
            staged.unlink(missing_ok=True)
    adapter = re.search(r'^\[gpu\] (.*)', log, re.MULTILINE)
    report['gpu'] = adapter[1] if adapter else None
    report['interpreted_entries'] = sorted(set(re.findall(
        r'interpreting untranslated code at (0x[0-9A-Fa-f]+)', log)))
    frames = sorted(shots.glob('frame_*.ppm'), key=lambda p: int(p.stem.split('_')[1]))
    if frames:
        report['last_frame'] = str(frames[-1])
        try:
            from PIL import Image
            with Image.open(frames[-1]) as frame:
                frame.save(out / 'last-frame.png')
            report['last_image'] = str(out / 'last-frame.png')
        except ImportError:
            pass
    (out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
