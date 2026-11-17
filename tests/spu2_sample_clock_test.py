import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

p = argparse.ArgumentParser()
p.add_argument('--runner', required=True)
p.add_argument('--fixture', type=Path, required=True)
args = p.parse_args()
fixture = json.loads(args.fixture.read_text())
base = base64.b64decode(fixture['base_reference_pcm_s16le_base64'], validate=True)
assert len(base) == 384 * 4
with tempfile.TemporaryDirectory(prefix='spu2-clock-') as temp:
    pcm, ram = Path(temp)/'audio.pcm', Path(temp)/'rings.ram'
    for case in fixture['cases_before_fix']:
        keyon = case['keyon_iop_cycle']
        result = subprocess.run([args.runner, str(pcm), str(keyon)], capture_output=True,
            text=True, timeout=15, env=dict(os.environ, SPU2_REFERENCE_RAM=str(ram)))
        assert result.returncode == 0, (keyon, result.returncode, result.stderr)
        shift = keyon // 768
        expected = bytes(shift * 4) + base[:(384-shift)*4]
        assert hashlib.sha256(expected).hexdigest() == case['reference_sha256']
        assert pcm.read_bytes() == expected, ('PCM timing differs from independent DAC', keyon)
        assert ram.stat().st_size == 0x4000
        assert hashlib.sha256(ram.read_bytes()).hexdigest() == case['reference_ring_ram_sha256'], ('ring RAM phase/data', keyon)
print('39 independent timed key-on waveforms and full DAC/voice capture rings match exactly')
