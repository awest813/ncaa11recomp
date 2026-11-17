"""Compare status transitions to an independent public-MMIO/DMA capture."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile
p=argparse.ArgumentParser()
p.add_argument('--runner',required=True)
p.add_argument('--fixture',type=Path,required=True)
a=p.parse_args()
expected=json.loads(a.fixture.read_text())['status_csv']
with tempfile.TemporaryDirectory(prefix='spu2-status-') as temp:
    output=Path(temp)/'status.csv'
    subprocess.run([a.runner,str(output)],check=True,timeout=15)
    actual=output.read_text()
    assert actual==expected, '\n'.join(f'{n}: native{a} reference{b}' for n,(a,b) in enumerate(zip(actual.splitlines(),expected.splitlines())) if a!=b)
print(f'{len(expected.splitlines())} independent SPU2 status observations match')
