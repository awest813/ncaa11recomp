import argparse
import subprocess

p = argparse.ArgumentParser()
p.add_argument('--runner', required=True)
args = p.parse_args()
for mode, expected, reason in [
    ('missing', 1, 'missing code at 0x00010000 (ra 0x00000000)'),
    ('limit', 0, 'frame limit reached'),
    ('exit', 0, 'Exit'),
    ('exec', 1, 'program asked to run another executable'),
    ('save-failure', 1, 'scheduled quick save failed'),
    ('close', 0, 'window closed'),
    ('failure-then-success', 1, 'synthetic failure'),
    ('success-then-failure', 1, 'synthetic failure'),
]:
    result = subprocess.run([args.runner, mode], capture_output=True, text=True, timeout=15)
    assert result.returncode == expected, (mode, result.returncode, result.stderr)
    stopped = [line for line in result.stderr.splitlines() if line.startswith('[ee] stopped after ')]
    assert len(stopped) == 1 and stopped[0].endswith(': ' + reason), (mode, stopped)
    if mode == 'limit':
        assert 'after 2 frames' in stopped[0], stopped
print('Runtime process status: missing code, normal stops, unsupported exec and failure precedence passed')
