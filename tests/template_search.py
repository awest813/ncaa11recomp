#!/usr/bin/env python3
"""ROM-free template search-area metadata regression."""
import argparse
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/'scripts'))
from gt4_core import elf
parser=argparse.ArgumentParser();parser.add_argument('--recompiler',required=True,type=Path);args=parser.parse_args()
with tempfile.TemporaryDirectory(prefix='ps2-template-search-') as temp:
    work=Path(temp);source=work/'input.elf';source.write_bytes(elf(0x100000,[(0x100000,struct.pack('<3I',0x24020001,0x03e00008,0))]));templates=work/'templates';templates.mkdir();(templates/'T00000.bin').write_bytes(struct.pack('<3I',0x24020001,0x03e00008,0));meta=templates/'T00000.txt';output=work/'generated'
    header='size c\npiece 0 3 1234\nweak 0\nat observed 10000\n'
    cmd=[str(args.recompiler.resolve()),str(source),'--templates',str(templates),'--out',str(output)]
    def run(text):
        meta.write_text(header+text);return subprocess.run(cmd,capture_output=True,text=True)
    def bounds():
        text=(output/'table.cpp').read_text();m=re.search(r'register_templates\([^,]+,\s*\d+u,\s*(0x[0-9A-Fa-f]+)u,\s*(0x[0-9A-Fa-f]+)u\)',text);assert m,text[-1000:];return tuple(int(x,16) for x in m.groups())
    p=run('');assert p.returncode==0,p.stderr;assert bounds()==(0x10000,0x1000c)
    p=run('search 8 2000000\n');assert p.returncode==0,p.stderr;assert bounds()==(8,0x2000000),bounds()
    previous=(output/'table.cpp').read_bytes()
    for text in ['search 0 2000000\n','search 9 2000000\n','search 8 2000004\n','search 10004 2000000\n','search 8 10008\n','search 2000000 8\n','search 100000008 2000000\n','search 8 2000000junk\n','search 8 2000000\nsearch 8 2000000\n']:
        p=run(text);assert p.returncode!=0,(text,p.stdout);assert 'search area' in p.stderr,p.stderr;assert (output/'table.cpp').read_bytes()==previous
print('Template default/explicit search areas, bounds, overflow, duplicates and no-clobber checks passed')
