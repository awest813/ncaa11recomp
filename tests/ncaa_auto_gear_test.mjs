import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync,openSync,readSync,closeSync} from 'node:fs';
import {gunzipSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {join} from 'node:path';
const {prepareUniformGear,uniformReader}=Function(readFileSync(new URL('../web/auto_gear.js',import.meta.url),'utf8')+
  ';return {prepareUniformGear,uniformReader}')();

test('split reads preserve cached bytes and only tag the intended offsets',async()=>{
  const input=Uint8Array.of(0,1,2,3,4,5);
  const read=uniformReader(async (at,n)=>input.subarray(at,at+n),[[1,8],[4,9]]);
  assert.deepEqual([...await read(0,6)],[0,8,2,3,9,5]);
  assert.deepEqual([...await read(1,3)],[8,2,3]);
  assert.deepEqual([...await read(4,1)],[9]);
  assert.deepEqual([...await read(2,2)],[2,3]);
  assert.deepEqual([...input],[0,1,2,3,4,5]);
});

test('a mismatched record cannot activate gear changes',async()=>{
  const input=Uint8Array.of(1,2,3);
  const selected=[{tag:{offset:0,length:3,sha256:'expected'}}];
  await assert.rejects(prepareUniformGear(input,{},[],selected,async()=>input,async()=>'other'),/Unrecognized/);
  assert.deepEqual([...input],[1,2,3]);
});

const dir=process.env.NCAA_GEAR_PACK,iso=process.env.NCAA_GEAR_DISC;
test('all live source and replacement bytes survive compaction and 24 new gear variants',
  {skip:!dir || !iso},async()=>{
  const {controls,switches}=JSON.parse(readFileSync(join(dir,'penn-state.json')));
  const tags=JSON.parse(readFileSync(new URL('../scripts/ncaa_uniform_tags.json',import.meta.url)));
  const selected=Object.entries(tags).map(([id,tag])=>({...controls[id],tag}));
  const raw=gunzipSync(readFileSync(join(dir,'team-art.n11gz')));
  const orig=Buffer.from(raw);
  const file=openSync(iso,'r');
  const read=async(at,n)=>{
    const bytes=Buffer.alloc(n);
    assert.equal(readSync(file,bytes,0,n,at),n);
    return bytes;
  };
  const digest=b=>createHash('sha256').update(b).digest('hex');
  let result;
  try { result=await prepareUniformGear(raw,controls,switches,selected,read,digest); }
  finally { closeSync(file); }
  const actual=result.registry;
  assert.equal(actual.length,12+4*(actual.readUInt32LE(20)+actual.readUInt32LE(24)));
  assert.equal(actual.readUInt32LE(16),orig.readUInt32LE(16)+24);
  const words=buf=>new Uint32Array(buf.buffer,buf.byteOffset+12,buf.length/4-3);
  const a=words(orig),b=words(actual);
  const starts=new Set([a.length]);
  for(let i=8196;i<a[2];i+=6) {starts.add(a[i+2]);starts.add(a[i+3]);}
  for(const row of [...switches,...Object.values(controls).flatMap(c=>c.rows)])
    for(const off of row.slice(1)) starts.add(off);
  const order=[...starts].sort((x,y)=>x-y);
  const lengths=new Map(order.slice(0,-1).map((x,i)=>[x,order[i+1]-x]));
  const same=(old,now)=>{
    const n=lengths.get(old);
    assert.ok(n>0 && now>=b[2]);
    assert.ok(orig.subarray(12+4*old,12+4*(old+n)).equals(actual.subarray(12+4*now,12+4*(now+n))));
  };
  const extra=new Map();
  for(const {tag,rows} of selected) for(const [hash,byte,x,y] of tag.changes){
    const [index,,variant]=rows.find(([i])=>a[i-3]===hash);
    extra.set(index-3,{variant,byte,x,y});
  }
  let cursor=8196;
  for(let bucket=4;bucket<8196;bucket+=2) {
    const end=cursor+6*b[bucket+1];
    assert.equal(b[bucket],cursor);
    for(let i=a[bucket];i<a[bucket]+6*a[bucket+1];i+=6) {
      for(const col of [0,1,4,5]) assert.equal(a[i+col],b[cursor+col]);
      same(a[i+2],b[cursor+2]);
      same(a[i+3],b[cursor+3]);
      cursor+=6;
      if(!extra.has(i)) continue;
      const {variant,byte,x,y}=extra.get(i);
      const pos=12+4*a[i+2];
      const source=Buffer.from(orig.subarray(pos,pos+4*lengths.get(a[i+2])));
      assert.equal(source[byte],x);
      source[byte]=y;
      const dst=12+4*b[cursor+2];
      assert.ok(source.equals(actual.subarray(dst,dst+source.length)));
      same(variant,b[cursor+3]);
      cursor+=6;
    }
    assert.equal(cursor,end);
  }
  assert.equal(cursor,b[2]);

  // A manual override must still recognize a quick save created on Automatic.
  const manual=selected.map(c=>({...c,automatic:false}));
  for(const {rows} of manual) for(const [i,,choice] of rows) a[i]=choice;
  const noRead=()=>assert.fail('Manual selections never need disc patches');
  const badBucket=a[4];
  a[4]++;
  const before=digest(orig);
  await assert.rejects(prepareUniformGear(orig,controls,switches,manual,noRead,digest),/Shared gear/);
  assert.equal(digest(orig),before);
  a[4]=badBucket;
  const initialPool=a[2];
  const locked=await prepareUniformGear(orig,controls,switches,manual,noRead,digest);
  assert.deepEqual(locked.patches,[]);
  const m=words(locked.registry);
  cursor=8196;
  for(let i=8196;i<initialPool;i+=6) {
    if(extra.has(i)) {
      assert.equal(m[cursor+3],m[cursor+9]);
      cursor+=6;
    }
    cursor+=6;
  }
  assert.equal(cursor,m[2]);
});
