#!/usr/bin/env python3
"""Exercise the independent game-trace adapter across the 32-bit IOP clock boundary.

ROM-free reset-to-boundary history: silent DAC samples and ordinary transfers
that finish after 2^32. Tests timestamp transport, not hardware audio accuracy.
"""
import argparse
import gzip
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--runner',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
    base=(1<<32)-400
    commands=[]
    def event(clock,kind,payload):commands.append((clock,kind,payload))
    for core in [0,1]:
        offset=core*0x400
        for address,value in [(offset+0x19A,0x8020),(offset+0x1A8,7+core),(offset+0x1AA,0)]:
            event(base,1,struct.pack('<III',address,2,value))
        event(base+core*17,3,struct.pack('<IIIII',core,0x10000+core*0x2000,16,1,5+core*3)+bytes(64))
    for clock,core,value in [(base+100,0,0x400),(base+100,1,0x400),(base+767,0,0x400),(base+768,0,0x80),(base+784,1,0x400),(base+785,1,0x80)]:
        event(clock,2,struct.pack('<III',core*0x400+0x344,2,value))
    commands.sort(key=lambda x:x[0])
    samples=((1<<32)+1536)//768+1
    footer_clock=samples*768+1
    trace=out/'clock.trace.gz';counts={0:1,1:6,2:6,3:2,5:samples,255:1};index=0;batch=bytearray();silence=struct.pack('<IIhh',5,4,0,0)
    with gzip.open(trace,'wb',compresslevel=1) as f:
        f.write(b'SPU2TRC1'+struct.pack('<II',1,768)+struct.pack('<QII',0,0,0))
        for frame in range(1,samples+1):
            clock=frame*768
            while index<len(commands) and commands[index][0]<clock:
                at,kind,data=commands[index];batch.extend(struct.pack('<QII',at,kind,len(data))+data);index+=1
            batch.extend(struct.pack('<Q',clock)+silence)
            if len(batch)>=1<<18:f.write(batch);batch.clear()
        assert index==len(commands)
        f.write(batch);footer=struct.pack('<6Q',sum(counts.values()),samples,6,6,2,0)
        f.write(struct.pack('<QII',footer_clock,255,len(footer))+footer)
    result_path=out/'reference.pcm'
    with (out/'run.log').open('w') as log:
        result=subprocess.run([str(a.runner.resolve()),'--spu2-trace',str(trace),str(result_path)],stdout=log,stderr=log,timeout=180,env=dict(os.environ,SPU2_REFERENCE_DISCARD_PCM='1'))
    report=json.loads(result_path.with_suffix('.pcm.json').read_text()) if result_path.with_suffix('.pcm.json').exists() else {}
    audit=dict(samples=samples,last_clock=footer_clock,crosses_uint32=True,returncode=result.returncode,reference=report,trace_sha256=hashlib.sha256(trace.read_bytes()).hexdigest(),input_scope='Complete silent reset history with two ordinary DMA deadlines straddling 2^32. Six status reads independently exercise both sides of each deadline.')
    (out/'report.json').write_text(json.dumps(audit,indent=2)+'\n')
    assert result.returncode==0 and report['stereo_samples']==report['exact_sample_frames']==samples and report['read_mismatches']==0,audit
    assert not result_path.exists(),'Compact reference unexpectedly wrote PCM'
    print(f'{samples} zero-output samples and 6 DMA status reads remain exact across 2^32 IOP cycles')
if __name__=='__main__':main()
