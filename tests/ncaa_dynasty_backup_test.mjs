import assert from 'node:assert/strict';
import test from 'node:test';
import {readFileSync} from 'node:fs';
import {createHash} from 'node:crypto';

const source=name=>readFileSync(new URL('../web/'+name,import.meta.url),'utf8');
const shell=source('shell.html');
const reader=shell.slice(shell.indexOf('async function readStartupState('),shell.indexOf('function requestState('));
const digest=bytes=>createHash('sha256').update(bytes).digest('hex');
const load=Function('stateDigest','CompressionStream','DecompressionStream',
  reader+'\n'+source('dynasty.js')+'\nreturn {dynastyBackup,readDynastyBackup}');
const {dynastyBackup,readDynastyBackup}=load(digest,CompressionStream,DecompressionStream);
const bytes=Uint8Array.from({length:65536},(_,i)=>i%251);

test('Dynasty backups round trip through structured clone and retain the original digest',async()=>{
  const packed=structuredClone(await dynastyBackup(bytes));
  assert.equal(packed.encoding,'gzip');
  assert.equal(packed.size,bytes.length);
  assert.ok(packed.bytes.length<bytes.length);
  assert.equal(packed.digest,digest(bytes));
  assert.deepEqual(await readDynastyBackup(packed),bytes);
});

test('legacy backups and browsers without compression still work',async()=>{
  const legacy=load(digest,undefined,undefined);
  const raw=await legacy.dynastyBackup(bytes);
  assert.equal(raw.encoding,undefined);
  assert.deepEqual(await readDynastyBackup(raw),bytes);
  assert.deepEqual(await legacy.readDynastyBackup(raw),bytes);
  await assert.rejects(legacy.readDynastyBackup(await dynastyBackup(bytes)),/gzip support/);
});

test('reject damaged backups, unsupported formats, incorrect digests and invalid lengths',async()=>{
  const record=await dynastyBackup(bytes);
  for (const patch of [{bytes:record.bytes.slice(0,-4)},{encoding:'bogus'},{size:bytes.length-1},
      {size:129*1024*1024},{digest:'wrong'},{bytes:null}]) {
    await assert.rejects(readDynastyBackup({...record,...patch}),/intact/);
  }
  await assert.rejects(readDynastyBackup(null),/intact/);
});
