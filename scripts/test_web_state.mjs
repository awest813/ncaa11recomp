// Run the shipped snapshot handlers against storage, files and native-call doubles.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
const shell=fs.readFileSync(process.env.NCAA_PLAYER_HTML || new URL('../web/shell.html',import.meta.url),'utf8');
const start=shell.indexOf('const saveStateButton ='),end=shell.indexOf('const aaInput =',start);
assert.ok(start>=0&&end>start);
const source=shell.slice(start,end);
const elements=new Map();
const element=id=>{if(!elements.has(id))elements.set(id,{disabled:false,hidden:true,files:[],addEventListener(type,fn){this[type]=fn;}});return elements.get(id);};
const files=new Map(), slots=new Map(), notes=[], core=new Uint8Array([1,2,3,4]), oldCard=new Uint8Array(8650752).fill(0xff);
files.set('/game/core.elf',core);files.set('/memcard/Mcd001.ps2',oldCard.slice());
let primed=0, accept=true, loads=0, failRecovery=false, fixture;
const context=vm.createContext({Uint8Array,Uint32Array,DataView,ArrayBuffer,URL,Date,crypto:webcrypto,
 document:{getElementById:element,body:{classList:{toggle(){}}},createElement:()=>({click(){}})},
 location:{pathname:'/',href:'http://localhost/',}, seasonEdition:true, Module:{running:true,discUrl:'disc.iso',noCard:false,ENV:{}},
 FS:{readFile:p=>{if(!files.has(p))throw Error('Missing file');return files.get(p).slice();},writeFile:(p,b)=>files.set(p,b.slice()),unlink:p=>files.delete(p)},
 primeRestoredAudio(){++primed;},note:s=>notes.push(s),confirm:()=>accept,aspect:'4:3',aspectSelect:{value:'4:3'},localStorage:{setItem(){}},fitCanvas(){},CARD_FILE:'/memcard/Mcd001.ps2',CARD_BYTES:8650752,
 menu:element('menu'),launchProgress(){},setTimeout(){},console,launcherFailure:false,
});
vm.runInContext(source,context);
const run=code=>vm.runInContext(code,context);
// A later success callback must never commit a write the player saw fail.
{
 let open,closes=0,writes=0,aborts=0;
 const db={close(){closes++;},transaction(){writes++;throw Error('Storage unavailable');}};
 context.indexedDB={open(){return open={result:db,transaction:{abort(){aborts++;}}};}};
 const blocked=context.stateSlot({},'backup');
 open.onblocked();
 await assert.rejects(blocked,/Close other player tabs/);
 open.onupgradeneeded();
 open.onsuccess();
 assert.deepEqual([writes,closes,aborts],[0,1,1]);
 const unavailable=context.stateSlot({},'backup');
 open.onsuccess();
 await assert.rejects(unavailable,/Storage unavailable/);
 assert.equal(closes,2);
 const tx={objectStore:()=>({put(){throw Error('Cannot clone snapshot');}})};
 db.transaction=()=>tx;
 const invalid=context.stateSlot({},'backup');
 open.onsuccess();
 await assert.rejects(invalid,/Cannot clone snapshot/);
 assert.equal(closes,3);
 tx.objectStore=()=>({put:()=>({result:'backup'})});
 const failed=context.stateSlot({},'backup');
 open.onsuccess();
 tx.error=Object.assign(new Error('Storage full'),{name:'QuotaExceededError'});
 tx.onabort();
 await assert.rejects(failed,{name:'QuotaExceededError'});
 const success=context.stateSlot({},'backup');
 open.onsuccess();
 tx.oncomplete();
 assert.equal(await success,'backup');
 assert.equal(closes,5);
}
context.stateSlot=async(value,key='main')=>{if(value===undefined)return slots.get(key);if(failRecovery&&key.includes('card-before'))throw Error('Recovery storage failed');slots.set(key,value);};
context.requestState=async loading=>{if(loading){++loads;if(files.get('/quicksave.state')[8]>=8)files.set('/memcard/Mcd001.ps2',oldCard.slice());}else files.set('/quicksave.state',fixture.slice());};
const crc=bytes=>{context.crcInput=bytes;return run('stateChecksum(crcInput)');};
function snapshot(version=18){
 const b=new Uint8Array((32<<20)+64),v=new DataView(b.buffer),text=(at,s)=>[...s].forEach((c,i)=>b[at+i]=c.charCodeAt(0));
 text(0,'PS2STATE');v.setUint32(8,version,true);text(12,'ee');text(b.length-(version>=8?24:8),'end');
 if(version>=8){v.setUint32(b.length-16,crc(core),true);v.setUint32(b.length-12,crc(oldCard),true);v.setUint32(b.length-8,3,true);v.setUint32(b.length-4,crc(b.subarray(0,-4)),true);}
 return b;
}
fixture=snapshot();
context.Module.buildInfo={elfChecksum:crc(core)};files.delete('/game/core.elf');
context.preIsoInfo=context.inspectState(fixture);context.checkStateGame(context.preIsoInfo);
assert.equal(files.has('/game/core.elf'),false,'ISO-only snapshot preflight uses fingerprint metadata before the executable is staged');
files.set('/game/core.elf',core);delete context.Module.buildInfo;
assert.equal(crc(new TextEncoder().encode('123456789')),0xcbf43926);
await context.saveState();const good=slots.get('main');assert.ok(good.digest&&good.bytes.length>32000000);
const importFile=async(bytes,size=bytes.length)=>{element('import-state-file').files=[{name:'test.state',size,async arrayBuffer(){return bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength);}}];await element('import-state-file').change();};
await importFile(new Uint8Array([1,2,3]));assert.equal(slots.get('main'),good,'wrong file preserves previous save');
const damaged=fixture.slice();damaged[1000]^=1;
await importFile(damaged);assert.equal(slots.get('main'),good,'checksum failure preserves previous save');
const wrong=fixture.slice(),wv=new DataView(wrong.buffer);wv.setUint32(wrong.length-16,123,true);wv.setUint32(wrong.length-4,crc(wrong.subarray(0,-4)),true);
await importFile(wrong);assert.equal(slots.get('main'),good,'another executable cannot replace the save');
run('setStateBusy(true)');await importFile(fixture);assert.equal(slots.get('main'),good,'busy import is rejected');run('setStateBusy(false)');
let finishImport;
element('import-state-file').files=[{name:'slow.state',size:fixture.length,
 arrayBuffer:()=>new Promise(resolve=>{finishImport=resolve;})}];
const importing=element('import-state-file').change();
assert.equal(run('stateBusy'),true);
await context.saveState();
await context.loadState();
assert.equal(slots.get('main'),good,'save cannot race a file read');
assert.equal(loads,0);
finishImport(damaged.buffer);
await importing;
assert.equal(run('stateBusy'),false);
assert.equal(slots.get('main'),good);
const newer=oldCard.slice();newer[0]=42;files.set('/memcard/Mcd001.ps2',newer);
accept=false;await context.loadState();assert.equal(loads,0);assert.equal(files.get('/memcard/Mcd001.ps2')[0],42);
accept=true;failRecovery=true;await context.loadState();assert.equal(loads,0,'failed recovery write prevents rollback');
assert.equal(primed,0);failRecovery=false;await context.loadState();assert.equal(primed,1);assert.equal(loads,1);assert.equal(files.get('/memcard/Mcd001.ps2')[0],255);
const recovery=[...slots].find(([k])=>k.includes('card-before'))?.[1];assert.equal(recovery.bytes[0],42,'newer card is retained before restoration');
assert.equal(element('recovery-card').hidden,false);assert.equal(run('aspect'),'16:9');
assert.equal(element('save-state').disabled,false);assert.equal(element('import-state').disabled,false);
const future=snapshot(19);await importFile(future);assert.equal(slots.get('main'),good,'future schema is rejected even with a valid checksum');
const statusPrevious=snapshot(17), inputDmaPrevious=snapshot(16), sampleClockPrevious=snapshot(15), cadencePrevious=snapshot(14), envelopePrevious=snapshot(13), reverbPrevious=snapshot(12), previous=snapshot(11), sweepPrevious=snapshot(10), gaussianPrevious=snapshot(9), olderPaired=snapshot(8);
for (const old of [statusPrevious,inputDmaPrevious,sampleClockPrevious,cadencePrevious,envelopePrevious,reverbPrevious,previous,sweepPrevious,gaussianPrevious,olderPaired]) { await importFile(old);assert.equal(slots.get('main').bytes[8],old[8],'previous paired versions remain importable');await context.loadState(); }
assert.equal(loads,11,'versions 8–17 restore paired cards');
const legacy=snapshot(7);await importFile(legacy);assert.equal(slots.get('main').bytes[8],7,'older snapshots remain importable');
await context.loadState();assert.equal(loads,12);assert.ok(notes.at(-1).includes('Older snapshots'));
console.log('Browser snapshots: integrity, game binding, safe import, rollback cancellation/recovery, shape and legacy compatibility passed');

// Startup URL states use the same checks/rollback recovery before launching.
context.launcherRuntimeReady=true;context.launcherFailure=false;context.launcherStarting=false;context.discReady=true;context.discBusy=false;context.missing=[];context.guestRoom=null;context.statusEl={};context.inviteButton={disabled:true};context.canvas={focus(){}};
context.prepareDiscBoot=async()=>{};context.prepareHdChalkboard=async()=>{};context.prepareHdBranding=async()=>{};context.prepareHdUi=async()=>{};context.prepareHdUniforms=async()=>{};context.prepareFieldLogos=async()=>{};
context.hdBranding=element('hd-branding');context.brandClear=element('hd-branding-clear');context.brandStatus=element('hd-branding-status');context.updateLaunchState=()=>{element('start').disabled=context.launcherStarting;};
let boots=0, audioStarts=0, download=fixture;
context.startAudio=async()=>{++audioStarts;};context.Module.callMain=()=>{++boots;};context.Module.arguments=[];
context.syncSettingsPause=()=>assert.equal(context.Module.running,true,'startup can synchronize overlay pause after marking the runtime active');
element('overlay').remove=function(){this.removed=true;};
context.fetch=async()=>({ok:true,body:{getReader(){let done=false;return {async read(){if(done)return {done:true};done=true;return {done:false,value:download};},async cancel(){},releaseLock(){}};}}});
const startAt=shell.indexOf("document.getElementById('start').addEventListener('click', async () => {");
const startEnd=shell.indexOf('\nif (!guestRoom && !missing.length) {',startAt);
assert.ok(startAt>0&&startEnd>startAt);vm.runInContext(shell.slice(startAt,startEnd),context);
context.Module.running=false;context.Module.stateUrl='http://localhost/start.state';download=wrong;
await element('start').click();assert.equal(boots,0);assert.equal(element('overlay').removed,undefined);assert.equal(element('start').disabled,false);
download=fixture;files.set('/memcard/Mcd001.ps2',newer.slice());accept=false;
await element('start').click();assert.equal(boots,0,'canceling a startup rollback retains the launch screen');
assert.equal(primed,12);accept=true;await element('start').click();assert.equal(primed,13);assert.equal(boots,1);assert.equal(audioStarts,1);
assert.equal(context.Module.ENV.PS2_LOCAL_DISC,'0');
assert.equal(context.Module.discReadAhead,null,'server discs use the ordinary reader');
assert.equal(context.Module.startStateFile,'/startup.state');assert.equal(files.get('/startup.state')[8],18);
assert.equal(context.Module.stateUrl,undefined,'validated bytes are staged, avoiding an unchecked second fetch');
assert.equal(element('overlay').removed,true);
// callMain can throw after removing the overlay or reject later through JSPI.
// Both failures must use runtime recovery rather than access a missing panel.
const savedSlot = slots.get('main'), aborts = [], runtimeDiagnostics = [];
context.console = { ...console, error: (...args) => runtimeDiagnostics.push(args) };
context.Module.onAbort = reason => { aborts.push(reason); context.Module.running = false; context.launcherFailure = true; };
context.Module.running = false; context.launcherFailure = false;
context.Module.callMain = () => Promise.reject(new Error('async engine failure'));
await element('start').click(); await Promise.resolve();
assert.equal(aborts.at(-1), 'async engine failure');
assert.equal(context.Module.running, false);
assert.equal(slots.get('main'), savedSlot, 'engine failure preserves the previous quick save');
context.Module.running = false; context.launcherFailure = false;
const getElement = context.document.getElementById;
context.document.getElementById = id => id === 'help' ? null : getElement(id);
context.Module.callMain = () => { throw new Error('sync engine failure'); };
await element('start').click();
assert.equal(aborts.at(-1), 'sync engine failure');
assert.equal(slots.get('main'), savedSlot);
assert.deepEqual(runtimeDiagnostics.map(args => args[1].message), ['async engine failure', 'sync engine failure']);
context.document.getElementById = getElement;
let canceled=false,released=false;
const oversized={ok:true,body:{getReader:()=>({async read(){return {done:false,value:{length:129<<20}};},async cancel(){canceled=true;},releaseLock(){released=true;}})}};
await assert.rejects(context.readStartupState(oversized),/too large/);assert.ok(canceled&&released);
console.log('Startup snapshot preflight, cancel/retry, cached staging and bounded download passed');

// Exercise the shipped/minified function too: HTML parsing replaces literal
// NULs with U+FFFD, which previously made every real snapshot fail validation.
const builtAt=process.argv.indexOf('--built-html');
if(builtAt>=0){
 const html=fs.readFileSync(process.argv[builtAt+1],'utf8').replaceAll('\0','\ufffd');
 const compiled=html.match(/function inspectState\([\s\S]*?(?=(?:let|var|const) stateGameChecksum)/)?.[0];
 assert.ok(compiled,'built HTML contains snapshot validation');
 vm.runInContext(compiled,context);
 context.compiledStatusPrevious=statusPrevious;context.compiledInputDmaPrevious=inputDmaPrevious;context.compiledSampleClockPrevious=sampleClockPrevious;context.compiledCadencePrevious=cadencePrevious;context.compiledEnvelopePrevious=envelopePrevious;context.compiledReverbPrevious=reverbPrevious;context.compiledSweepPrevious=sweepPrevious;context.compiledGaussianPrevious=gaussianPrevious;context.compiledOlderPaired=olderPaired;context.compiledPrevious=previous;context.compiledFuture=future;context.compiledFixture=fixture;context.compiledLegacy=legacy;context.compiledDamaged=damaged;
 assert.equal(run('inspectState(compiledFixture).version'),18);
 assert.equal(run('inspectState(compiledStatusPrevious).version'),17);
 assert.equal(run('inspectState(compiledInputDmaPrevious).version'),16);
 assert.equal(run('inspectState(compiledSampleClockPrevious).version'),15);
 assert.equal(run('inspectState(compiledCadencePrevious).version'),14);
 assert.equal(run('inspectState(compiledEnvelopePrevious).version'),13);
 assert.equal(run('inspectState(compiledReverbPrevious).version'),12);
 assert.equal(run('inspectState(compiledPrevious).version'),11);
 assert.equal(run('inspectState(compiledSweepPrevious).version'),10);
 assert.equal(run('inspectState(compiledGaussianPrevious).version'),9);
 assert.equal(run('inspectState(compiledOlderPaired).version'),8);
 assert.equal(run('inspectState(compiledLegacy).version'),7);
 assert.throws(()=>run('inspectState(compiledFuture)'),/version|supported/i);
 assert.throws(()=>run('inspectState(compiledDamaged)'),/damaged/);
 console.log('Built HTML snapshot validation passed after HTML NUL normalization');
}
