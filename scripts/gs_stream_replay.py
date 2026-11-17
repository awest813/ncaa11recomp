#!/usr/bin/env python3
"""Replay a GS dump/FIFO through the bounded host reader; retain selected screenshots.

Initial freeze and all packets are consumed in order by the unchanged independent
GS dispatcher/renderer. Raw/normalized stream hashes replace a redundant full dump.
"""
import argparse
import hashlib
import json
import lzma
import os
from pathlib import Path
import struct
import subprocess
import threading
import time

ROOT=Path(__file__).resolve().parents[1]
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument('--input',type=Path,required=True);p.add_argument('--runner',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--keep',required=True,help='Comma-separated dump screenshot ordinals');p.add_argument('--normalize-ntsc',action='store_true');p.add_argument('--require-zero-vram',action='store_true');p.add_argument('--drain',action='store_true');p.add_argument('--timeout',type=int,default=600);a=p.parse_args();out=a.out.resolve();out.mkdir(parents=True,exist_ok=False)
 keep=sorted(set(int(x) for x in a.keep.split(',')));assert keep and min(keep)>=1, 'Screenshot ordinals start at 1'
 src=lzma.open(a.input,'rb') if str(a.input).endswith('.xz') else a.input.open('rb',buffering=0)
 raw_hash=hashlib.sha256();normalized_hash=hashlib.sha256();raw_bytes=0
 def read(n):
  nonlocal raw_bytes
  data=bytearray()
  while len(data)<n:
   part=src.read(n-len(data))
   if not part:break
   data.extend(part)
  assert len(data)==n,(len(data),n)
  raw_hash.update(data);raw_bytes+=len(data);return bytes(data)
 def registers(data):
  if not a.normalize_ntsc:return data
  buf=bytearray(data);old=struct.unpack_from('<Q',buf,0x10)[0];assert old==0,old;struct.pack_into('<Q',buf,0x10,2<<13);return bytes(buf)
 header=read(8);magic,n=struct.unpack('<II',header);assert magic==0xFFFFFFFF and n<1<<20
 meta=read(n);size=struct.unpack_from('<I',meta,4)[0];assert size<=8<<20
 state=read(size);regs=read(8192);initial_vram=None
 if struct.unpack_from('<I',state)[0]==8 and len(state)>=364+(4<<20):
  vram=state[364:364+(4<<20)];initial_vram=dict(version=8,bytes=len(vram),sha256=hashlib.sha256(vram).hexdigest(),all_zero=not any(vram))
 if a.require_zero_vram:assert initial_vram and initial_vram['all_zero']
 prefix=header+meta+state+registers(regs);normalized_hash.update(prefix)
 seed=out/'seed.gs';seed.write_bytes(prefix+b'\1\0\1\1');(out/'images').mkdir();fifo=out/'packets.fifo';os.mkfifo(fifo);dummy=os.open(fifo,os.O_RDWR|os.O_NONBLOCK);errors=[];counts=dict(transfers=0,vsyncs=0,reads=0,registers=0);max_packet=0;done=threading.Event();last_field=0
 def feed():
  nonlocal regs,max_packet,last_field
  try:
   with fifo.open('wb',buffering=0) as dst:
    def write(data):
     normalized_hash.update(data);view=memoryview(data)
     while view:
      used=dst.write(view);assert used;view=view[used:]
    while True:
     tag=src.read(1)
     if not tag:break
     raw_hash.update(tag)
     nonlocal raw_bytes
     raw_bytes+=1
     if tag==b'\0':
      packet=read(5);length=struct.unpack_from('<I',packet,1)[0];assert length<=16<<20 and length%16==0
      body=read(length);max_packet=max(max_packet,length);write(tag+packet+body);counts['transfers']+=1
     elif tag==b'\1':
      value=read(1);last_field=value[0];write(tag+value);counts['vsyncs']+=1
     elif tag==b'\2':write(tag+read(4));counts['reads']+=1
     elif tag==b'\3':regs=read(8192);write(tag+registers(regs));counts['registers']+=1
     else:raise ValueError(tag)
    if a.drain:
     for _ in range(2):
      last_field^=1;buf=bytearray(registers(regs));csr=struct.unpack_from('<Q',buf,0x1000)[0];struct.pack_into('<Q',buf,0x1000,(csr&~0x2000)|(last_field<<13));write(b'\3'+buf+bytes([1,last_field]))
  except BaseException as exc:errors.append(repr(exc))
  finally:src.close();done.set()
 thread=threading.Thread(target=feed,daemon=True);thread.start();ini=out/'reference.ini';ini.write_text('[EmuCore/GS]\nScreenshotSize = 2\ndeinterlace_mode = 1\nlinear_present_mode = 0\n');command=[str(a.runner.resolve()),'-surfaceless','-renderer','sw','-swthreads','0','-noshadercache','-ini',str(ini),'-loop','1','-dumpdir',str(out/'images'),str(seed)]
 env=dict(os.environ,PS2_GS_REFERENCE_STREAM=str(fifo),PS2_GS_REFERENCE_KEEP=','.join(map(str,keep)))
 start=time.monotonic()
 with (out/'run.log').open('w') as log:
  process=subprocess.Popen(command,stdout=log,stderr=log,env=env)
  try:
   while process.poll() is None:
    if done.is_set() and dummy is not None:os.close(dummy);dummy=None
    if time.monotonic()-start>a.timeout:process.terminate();process.wait(timeout=10);raise TimeoutError('GS streaming replay')
    time.sleep(.05)
  finally:
   if dummy is not None:os.close(dummy)
   thread.join(10);fifo.unlink()
 assert process.returncode==0 and not errors and not thread.is_alive(),(process.returncode,errors)
 text=(out/'run.log').read_text();expected_records=sum(counts.values())+(4 if a.drain else 0);expected_vsyncs=counts['vsyncs']+(2 if a.drain else 0)
 assert f'[gs-stream] end records {expected_records} vsyncs {expected_vsyncs} failed 0' in text,text[-1500:]
 images={int(p.stem.rsplit('frame',1)[1]):dict(path=str(p),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in (out/'images').glob('*.png')};assert set(images)==set(keep),(images.keys(),keep)
 report=dict(command=command,returncode=process.returncode,records=counts,drain_vsyncs=2 if a.drain else 0,raw_bytes=raw_bytes,raw_sha256=raw_hash.hexdigest(),normalized_sha256=normalized_hash.hexdigest(),max_packet_bytes=max_packet,initial_vram=initial_vram,images=images,runner_sha256=hashlib.sha256(a.runner.read_bytes()).hexdigest(),scope='All original packets dispatched in order; only screenshots filtered. Memory bounded by initial freeze and largest transfer. Optional CMOD=2 supplied from traced NTSC SetGsCrt; no image transforms.')
 (out/'report.json').write_text(json.dumps(report,indent=2)+'\n');print(counts,'stream bytes',raw_bytes,'largest packet',max_packet,flush=True)
if __name__=='__main__':main()
