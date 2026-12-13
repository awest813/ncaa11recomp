import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';
import { webcrypto } from 'node:crypto';
const shell=fs.readFileSync(process.env.NCAA_PLAYER_HTML || new URL('../web/shell.html',import.meta.url),'utf8');
const elements=new Map();
const element=id=>{if(!elements.has(id))elements.set(id,{textContent:'',dataset:{},files:[],value:'',disabled:false,hidden:true,classList:{add(){},remove(){},toggle(){}},listeners:new Map(),addEventListener(type,fn){const list=this.listeners.get(type)||[];list.push(fn);this.listeners.set(type,list);},click(){},focus(){}});return elements.get(id);};
let fetchImpl=()=>{throw Error('Unexpected network read')}, allowReload=false;
const saved=new Map();
const staged=new Map();
const bodyClasses=new Map();
const context=vm.createContext({Blob,Uint8Array,DataView,TextDecoder,AbortController,URL,URLSearchParams,console,setTimeout,clearTimeout,crypto:webcrypto,statusEl:element('status'),FS:{writeFile:(p,b)=>staged.set(p,b)},
 document:{getElementById:element,addEventListener(){},body:{classList:{toggle(name,on){bodyClasses.set(name,on);}}}},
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
const canceledIso=file(iso(),'canceled.iso',true);
const checking=context.selectDisc(canceledIso);
assert.equal(element('cancel-disc-check').hidden,false);
assert.equal(element('start').disabled,true);
for(const fn of element('cancel-disc-check').listeners.get('click'))fn();
assert.equal(element('cancel-disc-check').hidden,true);
assert.equal(run('discBusy'),false);
assert.match(element('disc-status').textContent,/canceled/i);
await context.selectDisc(good);
canceledIso.release();
await checking;
assert.equal(context.Module.discFile,good,'a canceled local read cannot publish a result');
assert.equal(canceledIso.reads.length,1,'canceled local reads stop before another file slice');
let serverSignal;
fetchImpl=(_url,{signal})=>{serverSignal=signal;return new Promise((_resolve,reject)=>signal.addEventListener('abort',()=>reject(signal.reason),{once:true}));};
const checkingServer=context.selectDisc();
await context.selectDisc(good);
await checkingServer;
assert.equal(serverSignal.aborted,true,'selecting a local ISO aborts the previous server request');
assert.equal(element('start').disabled,false);
// Canceled file pickers leave the selected source intact.
element('disc-input').files=[];for(const fn of element('disc-input').listeners.get('change'))fn();assert.equal(context.Module.discFile,good);
element('bundled-controller-prompts').content='with-bumpers';
element('bundled-logo-pack').content='available';
element('bundled-menu-font').content='available';
const settingsStart=shell.indexOf("const hdChalkboard ="),settingsEnd=shell.indexOf('// One quick save',settingsStart);run(shell.slice(settingsStart,settingsEnd));
const change=async id=>{for(const fn of element(id).listeners.get('change'))await fn();};
assert.equal(element('open-menu-font').checked, true, 'bundled HD menu lettering defaults on');
element('open-menu-font').checked = false;
await change('open-menu-font');
assert.equal(element('lettered-prompts').checked, true, 'the bundled Xbox prompts default to enabled');
assert.equal(bodyClasses.get('use-lettered-bumpers'), true, 'the default preview includes both bumpers');
assert.equal(saved.has('ps2web-lettered-prompts'), false, 'the default does not overwrite a user preference');
element('lettered-prompts').checked = false;
await change('lettered-prompts');
const videoStart=shell.indexOf('// Presentation effects live'),videoEnd=shell.indexOf('const controlsButton',videoStart);
assert.ok(videoStart>0&&videoEnd>videoStart);run(shell.slice(videoStart,videoEnd));
let videoFlags;
context.Module._ps2web_video_options=flags=>{videoFlags=flags;};
context.Module.buildInfo={isoBoot:true};context.Module.bootId='SLUS_000.00';
run('applyInterlaceDefault();applyVideo()');assert.equal(videoFlags,0,'other titles keep the blend default');
context.Module.bootId='SLUS_219.32';
run('applyInterlaceDefault();applyVideo()');assert.equal(videoFlags,2,'NCAA ISO uses motion-aware interlace by default');
assert.equal(saved.has('ps2web-interlace'),false,'the automatic default stays separate from the user preference');
element('interlace').value='adaptive';await change('interlace');
assert.equal(videoFlags,2);assert.equal(saved.get('ps2web-interlace'),'adaptive');
element('aa').checked=true;await change('aa');assert.equal(videoFlags,3);
element('interlace').value='blend';await change('interlace');assert.equal(videoFlags,1);
run('applyInterlaceDefault();applyVideo()');assert.equal(videoFlags,1,'a saved blend choice wins over the automatic default');
// Logo-only and full display packs share the picker. A malformed file clears staged art.
context.navigator={gpu:{}};
context.FS.analyzePath=path=>({exists:staged.has(path)});
context.FS.unlink=path=>staged.delete(path);
context.note=()=>{};
context.Module.buildInfo={isoBoot:true};
const logoWords=3*(128*128+512*512);
const menuWords=(256*184+256*96+64*512)*5+3*32*32*17;
const playCallWords=(128*128+4*32*32+64*64)*17;
const displayFile=(magic,words)=>new Blob([magic,new Uint8Array(words*4)]);
const displayPath='/game/branding.n11brand';
for(const [magic,words] of [['N11BRND1',logoWords],['N11BRND2',logoWords+menuWords],['N11BRND3',logoWords+menuWords+playCallWords]]){
 element('hd-branding').files=[displayFile(magic,words)];
 await change('hd-branding');
 assert.match(element('hd-branding-status').textContent,/Display pack ready/);
 await context.prepareHdBranding();
 assert.equal(context.Module.hdBrandPrepared,true);
 assert.equal(context.Module.hdBrandIncludesUi,magic!=='N11BRND1');
 assert.equal(staged.get(displayPath).length,8+words*4);
}
const libraryPack = (count, entries) => {
 const header = new Uint8Array(4);
 new DataView(header.buffer).setUint32(0, count, true);
 return new Blob(['N11BRND4', header, new Uint8Array(entries * logoWords / 3 * 4)]);
};
assert.equal(await context.validateHdBranding(libraryPack(13, 13)), 'N11BRND4');
for (const invalid of [libraryPack(0, 0), libraryPack(31, 0), libraryPack(13, 12), libraryPack(1, 2)])
 await assert.rejects(context.validateHdBranding(invalid), /Invalid NCAA 11 display pack/);
element('hd-branding').files = [libraryPack(13, 13)];
await context.prepareHdBranding();
assert.equal(context.Module.hdBrandPrepared, true);
assert.equal(context.Module.hdBrandIncludesUi, false, 'a library pack can use the ISO-derived UI');
const warning=context.console.warn;
context.console.warn=()=>{};
element('hd-branding').files=[displayFile('N11BRND3',logoWords+menuWords)];
await change('hd-branding');
assert.match(element('hd-branding-status').textContent,/Invalid NCAA 11 display pack/);
await context.prepareHdBranding();
assert.equal(context.Module.hdBrandPrepared,false);
assert.equal(staged.has(displayPath),false);
context.console.warn=warning;
element('hd-branding').files=[];
let logoRequests = 0;
fetchImpl = async (url, options) => {
 assert.equal(url, 'branding.n11brand');
 assert.equal(options.cache, 'no-store');
 if (++logoRequests === 1) throw new TypeError('Transient network failure');
 return new Response(libraryPack(1, 1));
};
run('bundledLogosEnabled=true');
await context.prepareHdBranding();
assert.equal(context.Module.hdBrandPrepared, true, 'the private launcher loads supplied logos without a file selection');
assert.equal(context.Module.hdBrandIncludesUi, false);
assert.equal(logoRequests, 2, 'the launcher retries a failed bundled pack download');
element('hd-branding').files = [libraryPack(13, 13)];
await context.prepareHdBranding();
assert.equal(logoRequests, 2, 'a selected pack takes precedence over the supplied logos');
element('hd-branding').files = [];
run('bundledLogosEnabled=false');
await context.prepareHdBranding();
assert.equal(context.Module.hdBrandPrepared, false);
assert.equal(staged.has(displayPath), false);
assert.equal(logoRequests, 2);
const uniformPath = '/game/uniforms.n11unif';
const uniformFile = (count, payloadCount) => new Blob(['N11UNIF1', new Uint8Array([0, count]),
 new Uint8Array(payloadCount * 256 * 128 * 5 * 4)]);
element('field-markings').checked = false;
element('hd-uniforms').files = [uniformFile(1, 1)];
await change('hd-uniforms');
assert.match(element('hd-uniforms-status').textContent, /Texture pack ready/);
await context.prepareHdUniforms();
assert.equal(staged.get(uniformPath).length, 10 + 256 * 128 * 5 * 4);
for (const [count, payloadCount] of [[0, 0], [2, 1], [9, 1]]) {
 element('hd-uniforms').files = [uniformFile(count, payloadCount)];
 await context.prepareHdUniforms();
 assert.match(element('hd-uniforms-status').textContent, /Invalid NCAA 11 texture pack/);
 assert.equal(staged.has(uniformPath), false, 'the previous pack is cleared before validation');
}
const fieldFile = (flag, payload) => new Blob(['N11UNIF2', new Uint8Array([0, 0, flag]), new Uint8Array(payload)]);
const fieldBytes = 327200;
const readFieldPack = context.fieldPackFromDisc;
let fieldReads = 0;
const automaticField = new Uint8Array(await fieldFile(1, fieldBytes).arrayBuffer());
context.fieldPackFromDisc = async () => { fieldReads++; return automaticField; };
element('hd-uniforms').files = [];
element('field-markings').checked = true;
await context.prepareHdUniforms();
assert.deepEqual(staged.get(uniformPath), automaticField);
for (const source of [uniformFile(1, 1),
 new Blob(['N11UNIF2', new Uint8Array([0, 1, 0]), new Uint8Array(256 * 128 * 20)]),
 new Blob(['N11UNIF3', new Uint8Array([0, 0, 0, 1, 0, 0, 0, 0, 0]), new Uint8Array(32 * 32 * 20)])]) {
 element('hd-uniforms').files = [source];
 await context.prepareHdUniforms();
 const composed = staged.get(uniformPath);
 const original = new Uint8Array(await source.arrayBuffer());
 const legacy = original[7] === 49;
 await context.validateHdUniforms(new Blob([composed]));
 assert.equal(composed[10], 1);
 assert.deepEqual(composed.subarray(11, -fieldBytes), original.subarray(legacy ? 10 : 11));
 assert.deepEqual(composed.subarray(-fieldBytes), automaticField.subarray(11));
}
element('hd-uniforms').files = [fieldFile(1, fieldBytes)];
await context.prepareHdUniforms();
assert.equal(fieldReads, 4, 'custom field art takes precedence');
element('hd-uniforms').files = [];
element('field-markings').checked = false;
await context.prepareHdUniforms();
assert.equal(staged.has(uniformPath), false);
assert.equal(fieldReads, 4);
element('field-markings').checked = true;
context.fieldPackFromDisc = async () => { throw new Error('Unexpected ISO source'); };
await context.prepareHdUniforms();
assert.equal(staged.has(uniformPath), false);
assert.match(element('hd-uniforms-status').textContent, /Using original field markings/);
element('hd-uniforms').files = [uniformFile(1, 1)];
await context.prepareHdUniforms();
assert.equal(staged.get(uniformPath).length, 10 + 256 * 128 * 20);
assert.match(element('hd-uniforms-status').textContent, /loaded with original field markings/);
element('hd-uniforms').files = [];
context.fieldPackFromDisc = readFieldPack;
const generateUniforms = context.uniformPackFromDisc;
// Two touching number cells must stay independent through the upscale.
const numbers = new Uint8Array(128 * 128 * 4);
for (let i = 0; i < numbers.length; i += 4)
 numbers.set((i / 4) % 128 < 64 ? [220, 0, 0, 128] : [0, 80, 255, 40], i);
const scaledNumbers = context.scaleUniformAtlas(numbers, 128, 128, true, true);
for (const y of [0, 63, 193, 255]) for (const x of [0, 126, 127, 128, 129, 255]) {
 const i = (y * 256 + x) * 4;
 assert.deepEqual([...scaledNumbers.subarray(i, i + 4)], x < 128 ? [220, 0, 0, 128] : [0, 80, 255, 40]);
}
const generatedUniforms = [];
context.uniformPackFromDisc = async matchup => {
 generatedUniforms.push(matchup);
 return uniformFile(1, 1);
};
element('uniform-first-school').value = 'Florida';
await change('uniform-first-school');
assert.equal(element('uniform-first').value, '140', 'changing schools selects its home uniform');
assert.match(element('uniform-first').innerHTML, /Alternate A4/);
element('uniform-first-school').value = 'Arkansas';
await change('uniform-first-school');
element('uniform-second-school').value = 'LSU';
await change('uniform-second-school');
await change('uniform-second');
assert.equal(saved.get('ps2web-uniform-matchup'), '25,233');
element('field-markings').checked = false;
await context.prepareHdUniforms();
assert.equal(staged.get(uniformPath).length, 10 + 256 * 128 * 20);
element('hd-uniforms').files = [fieldFile(1, fieldBytes)];
await context.prepareHdUniforms();
assert.deepEqual(generatedUniforms, ['25,233'], 'selected file overrides matchup generation');
element('hd-uniforms').files = [];
element('uniform-first').value = '';
element('uniform-second').value = '364';
await change('uniform-second');
assert.equal(saved.get('ps2web-uniform-matchup'), ',364', 'a second-only choice persists in its original control');
await context.prepareHdUniforms();
element('uniform-first').value = '364';
await context.prepareHdUniforms();
assert.deepEqual(generatedUniforms, ['25,233','364','364'], 'matching selections read one uniform record');
context.uniformPackFromDisc = async () => { throw new Error('Unknown uniform record'); };
await context.prepareHdUniforms();
assert.equal(staged.has(uniformPath), false);
assert.match(element('hd-uniforms-status').textContent, /Using original uniforms/);
context.uniformPackFromDisc = generateUniforms;
element('uniform-first').value = element('uniform-second').value = '';
element('field-markings').checked = true;
await context.validateHdUniforms(fieldFile(1, fieldBytes));
await assert.rejects(context.validateHdUniforms(fieldFile(2, fieldBytes)), /Invalid NCAA 11 texture pack/);
await assert.rejects(context.validateHdUniforms(fieldFile(1, fieldBytes - 1)), /Invalid NCAA 11 texture pack/);
const detailFile = (count, size) => new Blob(['N11UNIF3', new Uint8Array([0, 0, 1, 0, 0, 0, count, 0, 0]),
 new Uint8Array(fieldBytes + size)]);
await context.validateHdUniforms(detailFile(1, 128 * 128 * 5 * 4));
await assert.rejects(context.validateHdUniforms(detailFile(1, 0)), /Invalid NCAA 11 texture pack/);
await assert.rejects(context.validateHdUniforms(detailFile(9, 9 * 128 * 128 * 5 * 4)), /Invalid NCAA 11 texture pack/);
// The launcher forwards complete ISO spans to the shared C++ UI builder.
const sourceFont = new Uint8Array([1, 2, 3]);
const sourceIcon = new Uint8Array([4, 5]);
run("isoUiSources.splice(0, isoUiSources.length, ['font', 40, 3], ['icon', 10, 2])");
const readUiSource = context.readDiscBytes;
const reads = [];
context.readDiscBytes = async (_file, _url, at, size) => {
  reads.push([at, size]);
  return at === 40 ? sourceFont : sourceIcon;
};
const hdUiPath = '/game/ui.rgba';
const rawUiPath = '/game/ui-source.bin';
let buildUi = true;
context.Module._ps2web_prepare_hd_ui = () => {
  assert.deepEqual(Array.from(staged.get(rawUiPath)), [1, 2, 3, 4, 5]);
  if (buildUi) staged.set(hdUiPath, new Uint8Array([6]));
  return Number(buildUi);
};
assert.equal(element('hd-ui').checked, true, 'HD UI defaults to enabled');
assert.equal(saved.has('ps2web-hd-ui'), false, 'the default is not stored as a user choice');
await context.prepareHdUi();
assert.deepEqual(reads, [[40, 3], [10, 2]], 'only the indexed artwork spans are read');
assert.equal(context.Module.hdUiPrepared, true);
assert.equal(staged.has(hdUiPath), true);
assert.equal(staged.has(rawUiPath), false, 'temporary input is discarded');
element('hd-ui').checked = false;
await change('hd-ui');
assert.equal(element('open-menu-font').disabled, true, 'menu lettering needs the HD texture pass');
assert.equal(saved.get('ps2web-hd-ui'), '0');
await context.prepareHdUi();
assert.equal(context.Module.hdUiPrepared, false);
assert.equal(staged.has(hdUiPath), false);
assert.equal(reads.length, 2, 'stock UI skips artwork reads');
element('hd-ui').checked = true;
await change('hd-ui');
context.Module.hdBrandIncludesUi = true;
await context.prepareHdUi();
assert.equal(staged.has(hdUiPath), false, 'a complete display pack supersedes the ISO UI');
assert.equal(reads.length, 2, 'a complete pack skips artwork reads');
context.Module.hdBrandIncludesUi = false;
buildUi = false;
context.console.warn = () => {};
await context.prepareHdUi();
context.console.warn = warning;
assert.equal(staged.has(hdUiPath), false, 'no partial payload survives an ISO mismatch');
assert.equal(staged.has(rawUiPath), false, 'temporary input is discarded on a mismatch');
assert.match(element('hd-ui-status').textContent, /Using original art/);
context.readDiscBytes = readUiSource;
// A heading mask changes alpha in the HD atlas and retains its source fingerprint.
run(`isoUiSources.splice(0, isoUiSources.length, ['base', 0, 1, '', 1, 1, 1, 2],
  ['team-rating-text', 1, 1, '', 2, 1, 2, 2])`);
const atlas = new Uint8Array(100).fill(64);
staged.set(hdUiPath, atlas);
context.FS.readFile = path => staged.get(path).slice();
const headingMask = new Blob(['N11FONT1', new Uint8Array([0, 128, 255, 32, 255, 255, 16, 255])]);
fetchImpl = async url => {
 assert.equal(url, 'team-heading.n11font');
 return new Response(headingMask);
};
const applyHeading = `applyOpenFontMask('${hdUiPath}', 'team-rating-text', 'team-heading.n11font', 'N11FONT1')`;
await run(applyHeading);
const patchedAtlas = staged.get(hdUiPath);
const patches = {39:0, 43:128, 51:32, 63:16};
for (let i = 0; i < atlas.length; ++i) {
 assert.equal(patchedAtlas[i], patches[i] ?? atlas[i], 'only the selected HD glyph alpha changes');
}
fetchImpl = async () => new Response(new Blob(['N11FONT1', new Uint8Array(8).fill(129)]));
await assert.rejects(run(applyHeading), /Invalid open-font atlas/);
assert.equal(staged.get(hdUiPath), patchedAtlas, 'an invalid mask leaves the verified atlas intact');
const promptOrder = ['cross-icon', 'circle-icon', 'square-icon', 'triangle-icon', 'l2-icon', 'r2-icon', 'l1-icon', 'r1-icon'];
const atlasOrder = ['r1-icon', 'r2-icon', 'square-icon', 'cross-icon', 'l2-icon', 'triangle-icon', 'l1-icon', 'circle-icon'];
run(`isoUiSources.splice(0, isoUiSources.length, ...${JSON.stringify(atlasOrder)}.map(name => [name, 0, 1, '', 32, 32, 32, 4]))`);
const iconBytes = 128 * 128 * 4, originalBytes = 32 * 32 * 4;
const prompts = new Uint8Array(8 + promptOrder.length * iconBytes);
prompts.set(Buffer.from('N11PAD02'));
for (const [index] of promptOrder.entries()) prompts.fill(index + 1, 8 + index * iconBytes, 8 + (index + 1) * iconBytes);
staged.set(hdUiPath, new Uint8Array(atlasOrder.length * (iconBytes + originalBytes)).fill(80));
fetchImpl = async url => {
 assert.equal(url, 'lettered-prompts.n11pad');
 return new Response(prompts);
};
assert.equal(await run(`applyLetteredPrompts('${hdUiPath}')`), true);
const promptUi = staged.get(hdUiPath);
for (const [index, name] of atlasOrder.entries()) {
 const base = index * (iconBytes + originalBytes);
 assert.ok(promptUi.subarray(base, base + originalBytes).every(value => value === 80), 'source fingerprint retained');
 assert.ok(promptUi.subarray(base + originalBytes, base + originalBytes + iconBytes)
   .every(value => value === promptOrder.indexOf(name) + 1), name + ' match uses its named layout');
}
prompts[11] = 129;
await assert.rejects(run(`applyLetteredPrompts('${hdUiPath}')`), /Invalid controller prompt alpha/);
assert.equal(staged.get(hdUiPath), promptUi, 'an invalid prompt pack leaves the verified textures intact');
const legacyPrompts = prompts.slice(0, 8 + 6 * iconBytes);
legacyPrompts.set(Buffer.from('N11PAD01'));
legacyPrompts[11] = 1;
staged.set(hdUiPath, new Uint8Array(atlasOrder.length * (iconBytes + originalBytes)).fill(80));
fetchImpl = async () => new Response(legacyPrompts);
assert.equal(await run(`applyLetteredPrompts('${hdUiPath}')`), false);
for (const name of ['l1-icon', 'r1-icon']) {
 const base = atlasOrder.indexOf(name) * (iconBytes + originalBytes) + originalBytes;
 assert.ok(staged.get(hdUiPath).subarray(base, base + iconBytes).every(value => value === 80));
}
const replayNames = ['dpad-icon', 'replay-dpad', 'replay-stop', 'replay-play', 'replay-left-stick',
 'replay-right-stick', 'replay-l3', 'replay-arrow', 'replay-ring'];
run(`isoUiSources.push(...${JSON.stringify(replayNames)}.map(name => [name, 0, 1, '', 32, 32, 32, 4]),
 ['start-screen-prompt', 0, 1, '', 256, 32, 32, 4])`);
const startPromptBytes = 1024 * 128 * 4;
const replayPack = new Uint8Array(8 + (promptOrder.length + replayNames.length) * iconBytes + startPromptBytes);
replayPack.set(Buffer.from('N11PAD03'));
replayPack.fill(42, 8);
const allUi = new Uint8Array(17 * (iconBytes + originalBytes) + 256 * 32 * 4 + startPromptBytes).fill(80);
staged.set(hdUiPath, allUi);
fetchImpl = async () => new Response(replayPack.slice(0, -1));
await assert.rejects(run(`applyLetteredPrompts('${hdUiPath}')`), /Invalid controller prompt pack/);
assert.equal(staged.get(hdUiPath), allUi);
fetchImpl = async () => new Response(replayPack);
assert.equal(await run(`applyLetteredPrompts('${hdUiPath}')`), true);
assert.ok(staged.get(hdUiPath).subarray(-startPromptBytes).every(value => value === 42));
assert.ok(staged.get(hdUiPath).subarray(17 * (iconBytes + originalBytes), -startPromptBytes)
 .every(value => value === 80));
const shared64 = ['scoreboard-badge', 'replay-camera-arrows', 'mode-highlight'];
run(`isoUiSources.push(...${JSON.stringify(shared64)}.map(name => [name, 0, 1, '', 64, 64, 64, 4]))`);
const sharedBytes = 3 * 64 * 64 * 17 * 4;
const withShared = new Uint8Array(allUi.length + sharedBytes).fill(80);
withShared.fill(36, allUi.length);
staged.set(hdUiPath, withShared);
const receiverPack = new Uint8Array(replayPack.length + 5 * 64 * 64 * 17 * 4);
receiverPack.set(replayPack);
receiverPack.set(Buffer.from('N11PAD04'));
receiverPack.fill(73, replayPack.length);
fetchImpl = async () => new Response(receiverPack);
assert.equal(await run(`applyLetteredPrompts('${hdUiPath}')`), true);
const expanded = staged.get(hdUiPath);
assert.equal(expanded.length, withShared.length + sharedBytes + 5 * 64 * 64 * 17 * 4);
assert.ok(expanded.subarray(withShared.length, withShared.length + sharedBytes).every(value => value === 36));
assert.ok(expanded.subarray(-sharedBytes).every(value => value === 73));
const cameraPack = new Uint8Array(receiverPack.length + 256 * 256 * 4);
cameraPack.set(replayPack);
cameraPack.set(Buffer.from('N11PAD05'));
cameraPack.fill(47, replayPack.length, replayPack.length + 256 * 256 * 4);
cameraPack.fill(73, replayPack.length + 256 * 256 * 4);
staged.set(hdUiPath, withShared);
fetchImpl = async () => new Response(cameraPack);
await run(`applyLetteredPrompts('${hdUiPath}')`);
const cameraUi = staged.get(hdUiPath);
const cameraOffset = allUi.length + 64 * 64 * 18 * 4;
for (const offset of [cameraOffset, cameraOffset + sharedBytes]) {
 assert.ok(cameraUi.subarray(offset - 64 * 64 * 4, offset).every(v => v === 36));
 assert.ok(cameraUi.subarray(offset, offset + 256 * 256 * 4).every(v => v === 47));
}
assert.ok(cameraUi.subarray(withShared.length + sharedBytes).every(v => v === 73));
run("isoUiSources.splice(0, isoUiSources.length, ['start-screen-art', 0, 1, '', 1, 1, 1, 2], ['start-screen-prompt', 0, 1, '', 1, 1, 1, 2])");
const title = new Blob(['N11TITLE', new Uint8Array(16).fill(17), new Uint8Array(16).fill(43)]);
fetchImpl = async url => {
 assert.equal(url, 'start-menu.n11title');
 return new Response(title);
};
staged.set(hdUiPath, new Uint8Array(40).fill(80));
await run(`applyTitlePack('${hdUiPath}', false)`);
assert.deepEqual(staged.get(hdUiPath), Uint8Array.from([
 ...new Uint8Array(4).fill(80), ...new Uint8Array(16).fill(17), ...new Uint8Array(20).fill(80),
]), 'the custom art preserves both fingerprints and the original prompt');
await run(`applyTitlePack('${hdUiPath}', true)`);
assert.ok(staged.get(hdUiPath).subarray(24).every(value => value === 43));
const intactTitle = staged.get(hdUiPath);
fetchImpl = async () => new Response(title.slice(0, title.size - 1));
await assert.rejects(run(`applyTitlePack('${hdUiPath}', true)`), /Invalid HD start menu pack/);
assert.equal(staged.get(hdUiPath), intactTitle);
element('lettered-prompts').checked = true;
await change('lettered-prompts');
assert.equal(bodyClasses.get('use-lettered-prompts'), true, 'the Controls panel previews the chosen labels');
assert.equal(bodyClasses.get('use-lettered-bumpers'), true);
element('hd-ui').checked = false;
await change('hd-ui');
assert.equal(bodyClasses.get('use-lettered-prompts'), false, 'original labels return when HD art is disabled');
element('hd-ui').checked = true;
await change('hd-ui');
assert.equal(bodyClasses.get('use-lettered-prompts'), true);
context.console.warn = () => {};
await context.prepareHdUi();
context.console.warn = warning;
assert.equal(bodyClasses.get('use-lettered-prompts'), false, 'failed HD preparation leaves the actual original labels visible');
assert.equal(bodyClasses.get('use-lettered-bumpers'), false);
delete context.Module.buildInfo;
element('hd-chalkboard').checked=true;await change('hd-chalkboard');assert.equal(saved.get('ps2web-hd-chalkboard'),'1');
element('scale').value='3';await change('scale');assert.equal(context.Module.ENV.PS2_SCALE,'3');assert.match(context.location.href,/PS2_SCALE=2/,'prelaunch changes do not reload away the local file');
element('aspect').value='4:3';await change('aspect');assert.equal(context.Module.arguments.includes('--widescreen'),false);
element('aspect').value='16:9';await change('aspect');assert.equal(context.Module.arguments.includes('--widescreen'),true);
element('audio-buffer').value='120';await change('audio-buffer');assert.equal(context.Module.ENV.PS2_AUDIO_BUFFER_MS,'120');
element('audio-buffer').value='80';await change('audio-buffer');
context.Module.running=true;element('hd-chalkboard').checked=false;await change('hd-chalkboard');assert.equal(element('hd-chalkboard').checked,true);
element('audio-buffer').value='160';await change('audio-buffer');assert.equal(element('audio-buffer').value,'80','canceling a live audio-buffer reload keeps the current choice');element('aspect').value='4:3';await change('aspect');assert.equal(element('aspect').value,'16:9','canceling reload restores the selected setting');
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
{
 const start=shell.indexOf('function fitCanvas() {'),end=shell.indexOf("window.addEventListener('resize', fitCanvas)",start);
 assert.ok(start>=0&&end>start);
 const canvas={clientWidth:1280,clientHeight:720,width:0,height:0};
 const resized=[];
 const player={buildInfo:{isoBoot:true},running:true,_ps2web_resize:(width,height)=>resized.push([width,height])};
 const outputHeightSelect={value:'720'};
 const sizing=vm.createContext({seasonEdition:false,canvas,menu:{hidden:true},guestRoom:null,window:{devicePixelRatio:2},Module:player,outputHeightSelect});
 vm.runInContext(shell.slice(start,end)+'\nfitCanvas();fitCanvas();',sizing);
 assert.deepEqual(resized,[[1280,720]],'Retina does not multiply the NCAA output surface');
 Object.assign(canvas,{clientWidth:640,clientHeight:360});
 vm.runInContext('fitCanvas()',sizing);
 assert.equal(resized.length,1,'the smaller CSS canvas retains its 2x backing resolution');
 Object.assign(canvas,{clientWidth:960,clientHeight:720});
 vm.runInContext('fitCanvas()',sizing);
 assert.deepEqual(resized.at(-1),[960,720],'the cap preserves the 4:3 aspect ratio');
 outputHeightSelect.value='480';
 vm.runInContext('fitCanvas()',sizing);
 assert.deepEqual(resized.at(-1),[640,480],'480p preserves standard aspect ratio');
 Object.assign(canvas,{clientWidth:1280,clientHeight:720});
 vm.runInContext('fitCanvas();fitCanvas();',sizing);
 assert.deepEqual(resized.slice(-2),[[640,480],[854,480]],'480p widescreen resizes exactly once');
 Object.assign(canvas,{clientWidth:960,clientHeight:720});
 delete player.buildInfo;
 vm.runInContext('fitCanvas()',sizing);
 assert.deepEqual(resized.at(-1),[1920,1440],'other games retain their existing high DPI output');
 // The season edition uses the selected output in every window, even at 1x DPR.
 sizing.seasonEdition=true;
 player.buildInfo={isoBoot:true};
 canvas.style={};
 resized.length=0;
 for (const [preset,aspect,width,height] of [
   ['720','16:9',1280,720],['480','16:9',854,480],['480','4:3',640,480],['720','4:3',960,720]
 ]) {
   outputHeightSelect.value=preset;
   sizing.aspect=aspect;
   const count=resized.length;
   for (const [clientWidth,clientHeight,dpr] of [[390,219,1],[1366,695,1],[800,900,1.5],[2560,1080,2],[0,0,1]]) {
     Object.assign(canvas,{clientWidth,clientHeight});
     sizing.window.devicePixelRatio=dpr;
     vm.runInContext('fitCanvas()',sizing);
     assert.deepEqual([canvas.width,canvas.height],[width,height]);
     assert.equal(canvas.style.objectFit,'contain');
   }
   assert.equal(resized.length,count+1,'viewport changes do not reallocate the season surface');
 }
 sizing.guestRoom={};
 sizing.aspect='16:9';
 vm.runInContext('fitCanvas()',sizing);
 assert.equal(resized.length,4,'guest frame sizes stay under the host control');
}
console.log('Launcher: bounded local/remote reads, ISO/game validation, failure recovery, selection races and settings reload behavior passed');
