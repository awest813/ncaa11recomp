"""Run a season replay with a disposable Chrome profile and buffered results."""

import argparse
import base64
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time


def check_opening_match(capture):
    """Verify the cold replay against opening data, including repeated jerseys."""
    from ncaa_dynasty import dynasty_plan

    plan = dynasty_plan()
    audio = capture['seasonAudio']
    if not audio['rosterEnabled'] or audio['openingPlayers'] != sum(map(len, plan['players'].values())):
        raise ValueError('The complete opening roster was not applied')
    sides = capture.get('openingMatch', [])
    if [(s['id'], s['name']) for s in sides] != [(96, 'Tulane'), (45, 'LSU')]:
        raise ValueError('Expected Tulane at LSU in the native match database')
    for side in sides:
        expected = [[pos, number, first + ' ' + last]
                    for pos, number, first, last in plan['players'][side['id']]]
        if len(expected) != 68 or sorted(side['rows']) != sorted(expected):
            missing = next((row for row in expected if row not in side['rows']), None)
            raise ValueError(f"{side['name']} live roster mismatch, expected {missing or '68 unique slots'}")
    return 'Verified all 136 in-game names, positions and jersey numbers for Tulane at LSU'


def run(args):
    scripts = Path(__file__).resolve().parent
    args.output.mkdir(parents=True, exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='season-', dir=args.output) as profile:
        chrome = subprocess.Popen([
            args.chrome, '--headless=new', '--incognito', '--no-first-run',
            '--no-default-browser-check', '--disable-component-update',
            '--disable-background-networking', '--disable-sync', '--disk-cache-size=1000000',
            # Disposable profiles cannot reuse a shader cache between trials.
            '--disable-gpu-shader-disk-cache',
            '--disable-background-timer-throttling', '--disable-renderer-backgrounding',
            '--autoplay-policy=no-user-gesture-required', '--enable-unsafe-webgpu',
            '--remote-debugging-port=0', '--user-data-dir=' + profile,
            *(['--use-angle=metal'] if sys.platform == 'darwin' else []), 'about:blank',
        ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            port_file = Path(profile, 'DevToolsActivePort')
            for _ in range(200):
                if chrome.poll() is not None:
                    raise RuntimeError('Chrome exited during startup')
                if port_file.is_file() and port_file.stat().st_size:
                    break
                time.sleep(.1)
            else:
                raise TimeoutError('Chrome did not publish a debugging port')
            port = port_file.read_text().splitlines()[0]
            names = args.trial == 'season-offense' and os.environ.get('PLAYABILITY_STOCK_ROSTER') != '1'
            env = dict(os.environ, PLAYABILITY_CHECK_NAMES='1' if names else '0', PLAYABILITY_CAPTURE_STDOUT='1',
                       PLAYABILITY_PCM_DIGEST='0' if args.live_audio_only else '1',
                       PLAYABILITY_FIELD_COSTS='1')
            result = subprocess.run([
                'node', scripts / 'probe_web_chalkboard.mjs', args.url, args.iso,
                args.output, port, args.trial,
            ], stdout=subprocess.PIPE, env=env)
        finally:
            if chrome.poll() is None:
                chrome.terminate()
                try:
                    chrome.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    chrome.kill()
                    chrome.wait()

    result.check_returncode()
    report = unpack_captures(result.stdout, args.trial, args.output, args.summary_only)
    from check_ncaa_display_probe import check_reset_audio, summarize_gameplay_cadence
    failures = []
    if names:
        try:
            print(check_opening_match(report[args.trial]))
        except ValueError as error:
            failures.append(str(error))
    if args.verify_reset:
        diagnostics = {}
        try:
            checked = check_reset_audio(args.output, report=report, diagnostics=diagnostics)
        except ValueError as error:
            failures.append(str(error))
            checked = dict(error=str(error), diagnostics=diagnostics)
        with (args.output / 'reset-audio.json').open('x') as f:
            json.dump(checked, f, indent=2)
            f.write('\n')
    try:
        summarize_gameplay_cadence(args.output, require_59=True, report=report)
    except (ValueError, SystemExit) as error:
        failures.append(str(error))
    if failures:
        raise SystemExit('\n'.join(failures))


def unpack_captures(stdout, trial, output, summary_only):
    # Validate the whole response before saving either file. Even when
    # discarding screenshots, require a completed capture for this trial.
    expected = {trial + '.png', 'browser-report.json.gz'}
    captures = {}
    for line in stdout.splitlines():
        if not line.startswith(b'CAPTURE '):
            print(line.decode(errors='replace'))
            continue
        _, filename, content = line.split(b' ', 2)
        name = filename.decode('ascii')
        if name not in expected:
            raise ValueError('Unexpected probe file ' + name)
        expected.remove(name)
        captures[name] = base64.b64decode(content, validate=True)
    if expected:
        raise RuntimeError('Incomplete capture, missing ' + ', '.join(sorted(expected)))
    report = json.loads(gzip.decompress(captures['browser-report.json.gz']))
    if not isinstance(report, dict) or set(report) != {trial}:
        raise ValueError('Expected only the requested replay: ' + trial)
    if not summary_only:
        for name, data in captures.items():
            with (output / name).open('xb') as f:
                f.write(data)
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('url', help='Local scripts/serve.py address with matching checkpoints')
    parser.add_argument('iso', type=Path)
    parser.add_argument('output', type=Path, help='New replay directory')
    parser.add_argument('trial', choices=['season-transition', 'season-minute', 'season-extended', 'season-three-minute',
                                          'season-offense', 'season-reset'])
    parser.add_argument('--chrome', default='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
                        if sys.platform == 'darwin' else 'google-chrome')
    parser.add_argument('--live-audio-only', action='store_true',
                        help='Time normal playback without writing a diagnostic WAV. Cannot verify PCM parity.')
    parser.add_argument('--summary-only', action='store_true',
                        help='Keep only timing and verification summaries. Discards the screenshot and raw report.')
    parser.add_argument('--verify-reset', action='store_true',
                        help='Check timing, command counts and raw audio against disc-roster data. '
                             'Set PLAYABILITY_STOCK_ROSTER=1 for a matching season-offense roster.')
    args = parser.parse_args()
    if args.verify_reset and (args.live_audio_only or args.trial not in ('season-offense', 'season-reset')):
        parser.error('--verify-reset requires a recorded season-offense or season-reset replay')
    if args.live_audio_only and args.trial == 'season-reset':
        parser.error('season-reset requires the reference audio recording')
    run(args)
