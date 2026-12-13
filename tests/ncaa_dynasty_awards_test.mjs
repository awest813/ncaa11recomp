import {gunzipSync} from 'node:zlib';
import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,openSync,readSync,closeSync} from 'node:fs';
import {createHash} from 'node:crypto';
const {dynastyTables,dynastyAwards,prepareDynastyAwards,awardChecksum,dynastyAwardOffset:at,dynastyAwardSize:size,bowlAwardIds,dynastyBowlNames}=
  Function(readFileSync(new URL('../web/dynasty.js',import.meta.url),'utf8')+
  ';return {dynastyTables,dynastyAwards,prepareDynastyAwards,awardChecksum,dynastyAwardOffset,dynastyAwardSize,bowlAwardIds,dynastyBowlNames}')();
const digest=b=>createHash('sha256').update(b).digest('hex');
test('trophy table CRC, untouched unknown revisions and unique award keys',async()=>{
  assert.equal(awardChecksum(Buffer.from('123456789')),0x0376e6e7);
  assert.equal(new Set(bowlAwardIds).size,32);
  assert.equal(await dynastyAwards(new Uint8Array(size),digest),null);
  const other={discBoot:{id:'unknown'}};
  await prepareDynastyAwards(other,()=>assert.fail(),digest);
  assert.equal(other.discReadAhead,undefined);
});
const iso=process.env.NCAA_GEAR_DISC;
test('Dynasty award names and descriptions use fixed fields, leaving every identity intact',{skip:!iso},async()=>{
  const fd=openSync(iso,'r');
  const data=Buffer.alloc(size+16);
  try {assert.equal(readSync(fd,data,0,data.length,at-8),data.length);}
  finally {closeSync(fd);}
  const stock=data.subarray(8,-8),before=Buffer.from(data);
  const patched=Buffer.from(await dynastyAwards(stock,digest));
  const label=(b,p,n)=>b.subarray(p,p+n).toString('latin1').split('\0')[0];
  for (const b of [stock,patched])
    assert.equal(awardChecksum(b.subarray(36,-4)),b.readUInt32LE(b.length-4));
  assert.deepEqual(stock.subarray(0,196),patched.subarray(0,196));
  let total=0;
  for(let p=196;p<size-4;p+=312) {
    const id=(stock.readUInt16LE(p+306)>>>6)&127;
    const idx=bowlAwardIds.indexOf(id);
    assert.deepEqual(stock.subarray(p+305,p+312),patched.subarray(p+305,p+312));
    if (idx>=0) {
      total++;
      assert.equal(label(patched,p,50),dynastyBowlNames[idx]);
      assert.ok(label(patched,p+50,255).includes(dynastyBowlNames[idx]));
    } else if (id===1) assert.equal(label(patched,p,50),'National Championship');
    else if (id===5) assert.equal(label(patched,p,50),'American Championship');
    else if (id===9) assert.equal(label(patched,p,50),'Pac-12 Championship');
    else if (id===0 || id>11) assert.deepEqual(stock.subarray(p,p+312),patched.subarray(p,p+312));
  }
  assert.equal(total,32);
  const read=async (file,url,p,n)=>data.subarray(p-at+8,p-at+8+n);
  const remote={discBoot:{id:'SLUS_219.32'}};
  await prepareDynastyAwards(remote,read,digest);
  const expected=Buffer.from(data);
  patched.copy(expected,8);
  for(const [p,n] of [[0,11],[5,360],[8,size],[size,16],[size+8,8],[11300,41]])
    assert.deepEqual(Buffer.from(await remote.discReadAhead(at-8+p,n)),expected.subarray(p,p+n));
  const local={discBoot:remote.discBoot,discFile:{slice:(a,b)=>data.subarray(a===0?0:a-at+8,b===at?8:undefined)}};
  await prepareDynastyAwards(local,read,digest);
  assert.deepEqual(Buffer.from(await local.discFile.arrayBuffer()),expected);
  assert.deepEqual(data,before);
});

for (const file of (process.env.NCAA_TITLE_STATES || '').split(':').filter(Boolean)) {
  test('all 33 postseason award IDs agree with '+file,()=>{
    const input=readFileSync(file);
    const {BOWL}=dynastyTables(file.endsWith('.gz')?gunzipSync(input):input);
    const ids=new Set();
    for(let i=0;i<BOWL.count;i++) {
      const idx=BOWL(i,'BIDX');
      if (idx>=32 && idx<=36) continue;
      const id=BOWL(i,'UTID');
      assert.equal(id,idx===37?1:bowlAwardIds[idx],dynastyBowlNames[idx]);
      ids.add(id);
    }
    assert.equal(ids.size,33);
  });
}
