import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
const shell=fs.readFileSync(new URL('../web/shell.html',import.meta.url),'utf8');
const elements=new Map();
const element=id=>{if(!elements.has(id))elements.set(id,{textContent:'',dataset:{},files:[],value:'',disabled:false,hidden:true,classList:{add(){},remove(){},toggle(){}},listeners:new Map(),addEventListener(type,fn){const list=this.listeners.get(type)||[];list.push(fn);this.listeners.set(type,list);},click(){},focus(){}});return elements.get(id);};
let fetchImpl=()=>{throw Error('Unexpected network read')}, allowReload=false;
const saved=new Map();
const staged=new Map();
const context=vm.createContext({Uint8Array,DataView,TextDecoder,AbortController,URL,URLSearchParams,console,setTimeout,clearTimeout,crypto:webcrypto,statusEl:element('status'),FS:{writeFile:(p,b)=>staged.set(p,b)},
 document:{getElementById:element,addEventListener(){},body:{classList:{toggle(){}}}},
 Module:{running:false,bootId:'SLUS_219.32',discUrl:'disc.iso',arguments:[],ENV:{}},guestRoom:null,missing:[],menu:{hidden:true},menuToggle:element('menu-toggle'),setMenu(){},
 fetch:(...args)=>fetchImpl(...args),location:{href:'http://localhost/?aspect=4:3&PS2_SCALE=2'},params:new URLSearchParams(),localStorage:{getItem:k=>saved.get(k),setItem:(k,v)=>saved.set(k,v)},confirm:()=>allowReload,fitCanvas(){},
});
const run=s=>vm.runInContext(s,context);
const start=shell.indexOf('// Disc selection stays'),end=shell.indexOf('const touchRoot =',start);assert.ok(start>0&&end>start);run(shell.slice(start,end));
run('launcherRuntimeReady=true');
function iso(id='SLUS_219.32'){
 const b=new Uint8Array(128*2048),v=new DataView(b.buffer),text=(at,s)=>[...s].forEach((c,i)=>b[at+i]=c.charCodeAt(0));
 b[32768]=1;text(32769,'CD001');b[32774]=1;v.setUint32(32768+80,128,true);v.setUint16(32768+128,2048,true);v.setUint32(32768+158,20,true);v.setUint32(32768+166,2048,true);
 const at=20*2048,name='SYSTEM.CNF;1',cnf='BOOT2 = cdrom0:\\'+id+';1\r\n';b[at]=48;v.setUint32(at+2,21,true);v.setUint32(at+10,cnf.length,true);b[at+32]=name.length;text(at+33,name);text(21*2048,cnf);
 const elfAt=at+48,elfName=id+';1';b[elfAt]=48;v.setUint32(elfAt+2,22,true);v.setUint32(elfAt+10,52,true);b[elfAt+32]=elfName.length;text(elfAt+33,elfName);text(22*2048,'\x7fELF\x01\x01');v.setUint16(22*2048+18,8,true);return b;
}
function file(bytes,name='game.iso',delayed=false){const reads=[];let release;const wait=delayed?new Promise(r=>release=r):Promise.resolve();return {name,size:bytes.length,reads,release:()=>release?.(),arrayBuffer(){throw Error('Whole ISO must never be buffered');},slice(at,to){reads.push([at,to]);return {async arrayBuffer(){await wait;return bytes.slice(at,to).buffer;}};}};}
assert.equal(context.bootId('cdrom0:\\SLUS_219.32;1'),'SLUS_219.32','build boot.txt uses a bare path');
const good=file(iso());await context.selectDisc(good);assert.equal(run('discReady'),true);assert.equal(element('start').disabled,false);assert.equal(context.Module.discFile,good);assert.ok(good.reads.reduce((n,[a,b])=>n+b-a,0)<5000,'only ISO metadata is read');
const bootBytes=iso().slice(22*2048,22*2048+52);
context.Module.buildInfo={isoBoot:true,elfBytes:52,elfSha256:Buffer.from(await webcrypto.subtle.digest('SHA-256',bootBytes)).toString('hex')};
await context.prepareDiscBoot();assert.deepEqual(staged.get('/game/core.elf'),bootBytes);assert.equal(staged.get('/game/boot.txt'),'cdrom0:\\SLUS_219.32;1\n');
staged.clear();context.Module.buildInfo.elfSha256='0'.repeat(64);await assert.rejects(context.prepareDiscBoot(),/different game revision/);assert.equal(staged.size,0,'a modified executable is never staged');
context.Module.buildInfo.elfBytes=100;await assert.rejects(context.prepareDiscBoot(),/executable is missing/);delete context.Module.buildInfo;
run('launcherStarting=true');await context.selectDisc(file(iso('SLUS_000.00')));assert.equal(context.Module.discFile,good,'cannot replace an ISO during boot preparation');run('launcherStarting=false');
await context.selectDisc(file(iso('SLUS_000.00')));assert.equal(run('discReady'),false);assert.match(element('disc-status').textContent,/different|disc is for/);
await context.selectDisc(file(new Uint8Array(100)));assert.equal(run('discReady'),false);assert.match(element('disc-status').textContent,/complete/);
await context.selectDisc(file(iso(),'archive.zip'));assert.equal(run('discReady'),false);assert.match(element('disc-status').textContent,/compressed/);
const corrupt=iso();corrupt[32769]=0;await assert.rejects(context.inspectDisc(file(corrupt),'',corrupt.length),/not a supported/);
const truncated=iso();new DataView(truncated.buffer).setUint32(32768+80,129,true);await assert.rejects(context.inspectDisc(file(truncated),'',truncated.length),/truncated/);
const badRoot=iso();new DataView(badRoot.buffer).setUint32(32768+166,2000000,true);await assert.rejects(context.inspectDisc(file(badRoot),'',badRoot.length),/root directory/);
let canceled=false;
fetchImpl=async()=>({status:200,headers:{get:()=>null},body:{async cancel(){canceled=true;}},arrayBuffer(){throw Error('A full remote ISO must never be buffered');}});
await assert.rejects(context.readDiscBytes(null,'disc.iso',0,10),/partial disc reads/);assert.equal(canceled,true);
fetchImpl=async()=>new Response(new Uint8Array(11),{status:206,headers:{'content-range':'bytes 0-9/100'}});
await assert.rejects(context.readDiscBytes(null,'disc.iso',0,10),/too much/);
fetchImpl=async()=>new Response(new Uint8Array(5),{status:206,headers:{'content-range':'bytes 0-9/100'}});
await assert.rejects(context.readDiscBytes(null,'disc.iso',0,10),/incomplete/);
fetchImpl=async()=>({ok:false});await context.selectDisc();assert.equal(run('discBusy'),false);assert.match(element('disc-status').textContent,/No server disc/);assert.equal(element('choose-disc').disabled,false);
const bytes=iso();fetchImpl=async(url,options)=>{if(options.method==='HEAD')return {ok:true,headers:{get:()=>String(bytes.length)}};const [a,b]=options.headers.Range.match(/\d+/g).map(Number);return new Response(bytes.slice(a,b+1),{status:206,headers:{'content-range':`bytes ${a}-${b}/${bytes.length}`}});};
await context.selectDisc();assert.equal(run('discReady'),true);assert.equal(context.Module.discFile,null);
const slow=file(iso('SLUS_000.00'),'slow.iso',true);const pending=context.selectDisc(slow);await context.selectDisc(good);slow.release();await pending;assert.equal(context.Module.discFile,good,'late validation cannot replace the newest selection');assert.equal(run('discReady'),true);
// Canceled file pickers leave the selected source intact.
element('disc-input').files=[];for(const fn of element('disc-input').listeners.get('change'))fn();assert.equal(context.Module.discFile,good);
const settingsStart=shell.indexOf("const scaleSelect ="),settingsEnd=shell.indexOf('// One quick save',settingsStart);run(shell.slice(settingsStart,settingsEnd));
const change=async id=>{for(const fn of element(id).listeners.get('change'))await fn();};
element('scale').value='3';await change('scale');assert.equal(context.Module.ENV.PS2_SCALE,'3');assert.match(context.location.href,/PS2_SCALE=2/,'prelaunch changes do not reload away the local file');
element('aspect').value='4:3';await change('aspect');assert.equal(context.Module.arguments.includes('--widescreen'),false);
element('aspect').value='16:9';await change('aspect');assert.equal(context.Module.arguments.includes('--widescreen'),true);
element('audio-buffer').value='120';await change('audio-buffer');assert.equal(context.Module.ENV.PS2_AUDIO_BUFFER_MS,'120');
element('audio-buffer').value='80';await change('audio-buffer');
context.Module.running=true;element('audio-buffer').value='160';await change('audio-buffer');assert.equal(element('audio-buffer').value,'80','canceling a live audio-buffer reload keeps the current choice');element('aspect').value='4:3';await change('aspect');assert.equal(element('aspect').value,'16:9','canceling reload restores the selected setting');
allowReload=true;element('scale').value='2';await change('scale');assert.equal(new URL(context.location.href).searchParams.has('PS2_SCALE'),false);
const abortStart=shell.indexOf('  onAbort: reason => {'),abortEnd=shell.indexOf('  onQuickState:',abortStart);
assert.ok(abortStart>0&&abortEnd>abortStart);
context.Module.onHalt=()=>{element('import-card').disabled=false;};
run('({' + shell.slice(abortStart,abortEnd) + '}).onAbort("test startup failure")');
assert.equal(element('start').disabled,true);
assert.equal(element('launch-retry').hidden,false);
assert.equal(element('import-card').disabled,true,'failed initialization cannot enable filesystem actions');
context.Module.running=false;
await context.selectDisc(good);
assert.equal(element('start').disabled,true,'selecting another disc cannot revive an aborted engine');
console.log('Launcher: bounded local/remote reads, ISO/game validation, failure recovery, selection races and settings reload behavior passed');
