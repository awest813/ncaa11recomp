import argparse
import subprocess
import tempfile
from pathlib import Path
import struct
import zlib

p = argparse.ArgumentParser()
p.add_argument('--runner', required=True)
args = p.parse_args()
for mode, expected, reason in [
    ('missing', 1, 'missing code at 0x00010000 (ra 0x00000000)'),
    ('limit', 0, 'frame limit reached'),
    ('exit', 0, 'Exit'),
    ('exec', 1, 'program asked to run another executable'),
    ('save-failure', 1, 'scheduled quick save failed'),
    ('save-failure-at-limit', 1, 'scheduled quick save failed'),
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
with tempfile.TemporaryDirectory(prefix='ps2-final-save-') as temp:
    path=Path(temp)/'final.state'
    for mode,field in [('save-at-limit',2),('resume-last-save',3)]:
        result=subprocess.run([args.runner,mode,str(path)],capture_output=True,text=True,timeout=20)
        assert result.returncode==0,(mode,result.returncode,result.stderr)
        assert f'stopped after {field} frames' in result.stderr and 'frame limit reached' in result.stderr
        if mode=='save-at-limit':
            data=path.read_bytes()
            assert len(data)>32<<20 and data[:8]==b'PS2STATE'
            assert zlib.crc32(data[:-4])==struct.unpack_from('<I',data,len(data)-4)[0]
            assert '[state] saved frame 2' in result.stderr
print('Runtime process status: missing code, normal stops, unsupported exec and failure precedence passed')
