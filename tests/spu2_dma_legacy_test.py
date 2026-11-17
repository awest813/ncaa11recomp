import argparse
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
p=argparse.ArgumentParser()
p.add_argument('--runner',required=True)
p.add_argument('--fixture',type=Path,required=True)
a=p.parse_args();fixture=json.loads(a.fixture.read_text())
with tempfile.TemporaryDirectory(prefix='spu2-dma-legacy-') as temp:
    for case in fixture['cases']:
        data=(a.fixture.parent/case['file']).read_bytes()
        assert hashlib.sha256(data).hexdigest()==case['sha256']
        raw=gzip.decompress(data);assert hashlib.sha256(raw).hexdigest()==case['raw_sha256']
        path=Path(temp)/'iop.state';path.write_bytes(raw)
        subprocess.run([a.runner,str(path),str(case['core'])],check=True,timeout=15)
print('Two original-reader-verified legacy17 pending-callback states migrate safely')
