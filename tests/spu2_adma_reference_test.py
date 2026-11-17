"""Match clocked ADMA PCM and input/capture RAM to pinned independent fixtures."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument('--runner', required=True)
p.add_argument('--fixture', type=Path, required=True)
a = p.parse_args()
fixture = json.loads(a.fixture.read_text())
with tempfile.TemporaryDirectory(prefix='spu2-adma-') as temp:
    pcm, ram = Path(temp)/'audio.pcm', Path(temp)/'rings.ram'
    for case in fixture['cases']:
        result = subprocess.run([a.runner, str(pcm), str(case['core']), str(case['phase'])],
            capture_output=True, text=True, timeout=15,
            env=dict(os.environ, SPU2_REFERENCE_RAM=str(ram)))
        assert result.returncode == 0, (case, result.returncode, result.stderr)
        assert pcm.stat().st_size == 4096 and ram.stat().st_size == 0x5000
        for kind, path in [('pcm', pcm), ('ram', ram)]:
            assert hashlib.sha256(path.read_bytes()).hexdigest() == case[kind+'_sha256'], (kind, case)
print(f"{len(fixture['cases'])} independent ADMA phase/core waveforms and input/capture RAM windows match exactly")
