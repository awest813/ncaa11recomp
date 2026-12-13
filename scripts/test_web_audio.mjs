// Exercise the shipped AudioWorklet with synthetic PCM; no game data or browser required.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {dirname, join} from 'node:path';
import vm from 'node:vm';

const built = process.argv.indexOf('--built-html');
const shell = fs.readFileSync(built < 0 ? new URL('../web/shell.html', import.meta.url) : process.argv[built + 1], 'utf8');
// Run the actual asynchronous queue wait with a synthetic wake token.
// A hidden tab, a paused player and explicit timeouts must keep their waits.
{
  const queue = built < 0
    ? fs.readFileSync(new URL('../runtime/src/gs/queue.cpp', import.meta.url), 'utf8')
    : fs.readFileSync(join(dirname(process.argv[built + 1]), 'ps2web.js'), 'utf8');
  const sourceWait = built < 0
    ? queue.match(/EM_ASYNC_JS\(void, ps2_wait_async,.*?, \{([\s\S]*?)\n\}\);/)?.[1]
    : queue.match(/function __asyncjs__ps2_wait_async\([^)]*\)\{([\s\S]*?)\}__asyncjs__ps2_wait_async\.sig/)?.[1];
  assert.ok(sourceWait, 'missing asynchronous render wait');
  const waits = [];
  const Module = {running:true,shortRenderWait:true};
  const document = {hidden:false};
  const HEAP32 = new Int32Array(8);
  const wait = vm.runInNewContext('(async (word,seen,timeout_ms)=>{' + sourceWait + '})', {
    Module, document, HEAP32, growMemViews(){}, Asyncify:{handleAsync:fn=>fn()},
    Atomics:{waitAsync(heap,index,token,delay){
      assert.equal(heap,HEAP32);
      assert.equal(index,2);
      assert.equal(token,17);
      waits.push(delay);
      return {async:true,value:Promise.resolve('ok')};
    }},
  });
  const check = (timeout=50)=>wait(8,17,timeout);
  await check();
  Module.onRestoreAudio=()=>{}; await check();
  Module.onRestoreAudio=null; Module.onSceneFrame=()=>{}; await check();
  await check(12); await check(-1);
  document.hidden=true; await check(); document.hidden=false;
  Module.shortRenderWait=false; await check(); Module.shortRenderWait=true;
  Module.running=false; await check();
  assert.deepEqual(waits,[4,2,2,12,-1,50,50,50]);
}
const source = shell.match(/const workletSource = `([\s\S]*?)`;/)?.[1];
assert.ok(source, 'embedded AudioWorklet is present');
let Processor;
vm.runInNewContext(source, {
  AudioWorkletProcessor: class {
    constructor() { this.port = { messages: [], postMessage(value) { this.messages.push(value); } }; }
  },
  registerProcessor(name, processor) { assert.equal(name, 'ps2-output'); Processor = processor; },
});

function session(counter = 0, bufferMs, restoring = false, sampleRate = 48000) {
  const capacity = 16384;
  const buffer = new SharedArrayBuffer(20 + capacity * 4);
  const ring = new Uint32Array(buffer, 0, 4);
  const samples = new Int16Array(buffer, 16, capacity * 2);
  const pause = new Uint32Array(buffer, 16 + capacity * 4, 1);
  ring.set([counter, counter, capacity, 0]);
  const processor = new Processor({ processorOptions: { buffer, base: 0, bufferMs, restoring, sampleRate } });
  return {
    ring,
    pause,
    processor,
    push(frames, left = 16384, right = -8192) {
      let write = ring[0];
      assert.ok(((write - ring[1]) >>> 0) + frames <= capacity);
      for (let i = 0; i < frames; ++i, write = (write + 1) >>> 0) {
        const at = (write & (capacity - 1)) * 2;
        samples[at] = left; samples[at + 1] = right;
      }
      Atomics.store(ring, 0, write);
    },
    render() {
      const channels = [new Float32Array(128), new Float32Array(128)];
      assert.equal(processor.process([], [channels]), true);
      return channels;
    },
  };
}
{
  const s = session(0, 80);
  s.push(12288);
  for (let i = 0; i < 98; ++i) s.render();
  s.push(1600);
  s.render();
  assert.equal(s.ring[1], 12288, 'default buffering retains full recovery after fade-out');
}
for (const [ms, frames] of [[80,2880],[120,4800],[160,6720],[200,8192]]) {
  const s = session(0xfffffff0, ms);
  s.push(frames - 1);
  assert.equal(s.render()[0].at(-1), 0, 'hold until selected startup reserve is available');
  s.push(1);
  assert.ok(s.render()[0].at(-1) > 0);
  assert.equal(s.processor.missingPcmFrames, 0);
  assert.equal(s.processor.underruns, 0);
}
{
  const s = session(0, 160);
  s.push(12288);
  for (let i = 0; i < 98; ++i) s.render();
  s.push(2879);
  s.render();
  assert.equal(s.ring[1], 12288, 'after fade-out keep a full recovery buffer');
  s.push(1);
  s.render();
  assert.equal(s.ring[1], 12416, 'recovery does not repeat the longer startup wait');
  assert.equal(s.processor.shortRecoveries, 0, 'no tail blend after complete fade-out');
}
{
  const s = session();
  s.push(4096);
  s.render(); s.render();
  s.pause[0] = 1;
  const fade = s.render()[0];
  assert.ok(fade[0] > 0.49 && fade.at(-1) < 0.25, 'pausing fades the last sample out');
  s.push(128);
  s.render();
  assert.ok(s.render().every(channel => channel.every(value => value === 0)), 'a paused game is silent');
  assert.equal(s.ring[0], s.ring[1], 'the consumer drops late PCM while paused');
  assert.equal(s.processor.underruns, 0);
  assert.equal(s.processor.missingPcmFrames, 0);
  s.pause[0] = 0;
  s.push(2880);
  assert.ok(Math.abs(s.render()[0][0] - 0.5 / 240) < 1e-8, 'resuming fades in fresh PCM');
}

for (const counter of [0, 0xfffffff0]) {
  const s = session(counter);
  s.push(64);
  assert.ok(s.render().every(channel => channel.every(value => value === 0)), 'startup stays silent');
  assert.equal(s.ring[1], counter, 'prebuffering preserves arriving PCM');
  assert.equal(s.ring[3], 1, 'the producer can switch to audio pacing while buffering');
  s.push(2816);
  const [left, right] = s.render();
  assert.ok(Math.abs(left[0] - 0.5 / 240) < 1e-8, 'startup fades in');
  assert.ok(Math.abs(right[0] + 0.25 / 240) < 1e-8, 'stereo stays independent');
  const steady = s.render();
  assert.equal(steady[0][127], 0.5);
  assert.equal(steady[1][127], -0.25);
  assert.ok(s.render()[0].every(value => value === 0.5), 'steady PCM is unmodified');
  // 2880 frames leaves 64 samples in the final quantum. The remaining
  // output must fade, rather than jump or replay the tail indefinitely.
  for (let i = 0; i < 19; ++i) s.render();
  const edge = s.render()[0];
  assert.equal(edge[63], 0.5);
  assert.ok(edge[64] < 0.5 && edge[64] > 0.49, 'partial-quantum starvation fades');
  assert.ok(Math.abs(edge[64] - edge[63]) < 0.003);
  s.render(); s.render();
  assert.ok(s.render().every(channel => channel.every(value => value === 0)), 'starvation reaches silence');
  assert.equal(s.ring[1], s.ring[0], 'all available PCM is consumed, including counter wrap');
  const read = s.ring[1];
  s.push(64);
  s.render();
  assert.equal(s.ring[1], read, 'recovery also waits for a full prebuffer');
  assert.equal(s.processor.refillWaitFrames, 128, 'only prebuffering with queued PCM counts as a refill wait');
  s.push(2816);
  assert.ok(Math.abs(s.render()[0][0] - 0.5 / 240) < 1e-8, 'recovery fades in again');
}
{
  const s = session();
  s.push(2880);
  for (let i = 0; i < 96; ++i) { s.render(); s.push(128); }
  const before = s.ring[1];
  for (let i = 0; i < 23; ++i) s.render();
  assert.equal(s.processor.underruns, 1);
  assert.equal(s.processor.missingPcmFrames, 64);
  s.push(256);
  const resumed = s.render()[0];
  assert.equal(s.ring[1] - before, 3008, 'an isolated gap can recover before the full prebuffer refills');
  assert.ok(resumed[0] >= 0.36 && resumed[0] < 0.38, 'recover from the current fade gain');
  assert.equal(s.processor.missingPcmFrames, 64);
  assert.equal(s.processor.underruns, 1);
  s.render(); s.render();
  const stopped = s.ring[1];
  s.push(256);
  s.render();
  assert.equal(s.ring[1], stopped, 'repeated shortages use the full prebuffer');
}
{
  const s = session();
  s.push(2880, 30000, -24000);
  for (let i = 0; i < 96; ++i) { s.render(); s.push(128, 30000, -24000); }
  for (let i = 0; i < 22; ++i) s.render();
  const before = s.render();
  s.push(256, -30000, 24000);
  const resumed = s.render();
  for (let ch = 0; ch < 2; ++ch) {
    let previous = before[ch].at(-1);
    for (const sample of resumed[ch]) {
      assert.ok(Math.abs(sample - previous) < 0.04, 'isolated recovery blends across a polarity change');
      previous = sample;
    }
  }
  assert.ok(resumed[0][127] < 0 && resumed[1][127] > 0);
  assert.equal(s.ring[0] - s.ring[1], 128, 'the bridge consumes new stereo PCM at the device rate');
  assert.equal(s.processor.shortRecoveries, 1);
  const steady = s.render();
  assert.equal(steady[0][127], -30000 / 32768);
  assert.equal(steady[1][127], 24000 / 32768);
}
{
  const s = session(); s.push(2880); s.render(); s.render();
  s.processor.port.onmessage({ data: 'reset' });
  assert.equal(s.processor.playing, false);
  assert.equal(s.processor.left, 0, 'device recovery clears the previous output');
}
{
  const s = session(0xfffffff0);
  s.push(4096);
  s.render();
  const oldWrite = s.ring[0];
  Atomics.store(s.ring, 3, 2);
  assert.ok(s.render().every(channel => channel.every(value => value === 0)), 'returning device clears stale PCM');
  assert.equal(s.ring[1], oldWrite, 'consumer advances its own cursor to the producer');
  assert.equal(s.ring[3], 1, 'the emulator can switch back to audio pacing');
  s.push(2879);
  assert.ok(s.render().every(channel => channel.every(value => value === 0)), 'recovery waits for new PCM');
  assert.equal(s.ring[1], oldWrite);
  s.push(1);
  assert.ok(Math.abs(s.render()[0][0] - 0.5 / 240) < 1e-8, 'fresh prebuffer fades in');
}
{
  const s = session(); s.push(2880);
  for (let i = 0; i < 400; ++i) { s.render(); s.push(128); }
  const report = s.processor.port.messages.at(-1);
  assert.ok(report.renderedFrames >= 48000 && report.nonSilentFrames > 47000);
  assert.equal(report.underruns, 0, 'steady output diagnostics do not invent starvation');
  assert.equal(report.missingPcmFrames, 0);
}

// A live change never discards the queued samples or restarts the fade.
{
  const s = session(0xfffffff0, 80);
  s.push(4096);
  s.render(); s.render();
  const before = s.ring[1];
  s.processor.port.onmessage({data:{bufferMs:160}});
  assert.equal(s.processor.startFrames,6720);
  assert.equal(s.ring[1],before);
  assert.ok(s.render()[0].every(v=>v===0.5));
  s.processor.port.onmessage({data:{bufferMs:NaN}});
  assert.equal(s.processor.startFrames,6720);
  s.pause[0]=1; s.render(); s.pause[0]=0;
  s.push(2880);
  assert.ok(s.render()[0].every(v=>v===0));
  s.processor.port.onmessage({data:{bufferMs:80}});
  assert.ok(s.render()[0].at(-1)>0);
  assert.equal(s.processor.underruns,0);
}

// Automatic quick loads leave room for the temporary presentation queue.
// Returning to a fixed 200 ms setting restores the original prebuffer.
{
  const s=session(0,200,true);
  assert.equal(s.processor.startFrames,4080);
  s.processor.port.onmessage({data:{bufferMs:200, restoring:false}});
  assert.equal(s.processor.startFrames,8192);
  s.processor.port.onmessage({data:{bufferMs:200, restoring:true}});
  assert.equal(s.processor.startFrames,4080);
  s.push(4079);s.render();
  assert.equal(s.ring[1],0,'do not start before 85 ms are buffered');
  s.push(1);s.render();
  assert.equal(s.ring[1],128,'begin on the first block with 85 ms queued');
  assert.equal(s.processor.resumeFrames,2880,'gap recovery retains the 60 ms threshold');
}

// Drive the real buffer selector, including a manual override after a gap.
{
  const controls = shell.slice(shell.indexOf('const audioBufferSelect ='),shell.indexOf('// One quick save'));
  const targets=[],updates=[],prefs=new Map();
  const selector={addEventListener(type,fn){this.change=fn;}},detail={};
  const device=vm.createContext({
    params:new URLSearchParams(),seasonEdition:true,settingsPaused:false,
    document:{hidden:false,getElementById:id=>id==='audio-buffer'?selector:detail},
    Module:{running:true,ENV:{},_ps2web_audio_target:ms=>targets.push(ms)},
    node:{port:{postMessage:msg=>updates.push(msg.bufferMs)}},
    localStorage:{getItem:k=>prefs.get(k),setItem:(k,v)=>prefs.set(k,v)}
  });
  vm.runInContext(controls,device);
  const gap=(second,missing=1800)=>device.observeAudio({underruns:0,missingPcmFrames:0},
    {renderedFrames:48000*second,underruns:1,missingPcmFrames:missing});
  const choose=value=>{selector.value=value;selector.change();};
  assert.equal(selector.value,'auto');
  gap(1);gap(4,64);gap(5);
  assert.deepEqual(targets,[]);
  gap(6);
  assert.deepEqual(targets,[160]);
  assert.match(detail.textContent,/160 ms/);
  gap(7);gap(8);
  assert.deepEqual(targets,[160]);
  gap(17);gap(18);gap(32);gap(33);
  assert.deepEqual(targets,[160]);
  assert.equal(prefs.size,0,'temporary adjustments stay in session');
  choose('80');gap(36);gap(37);
  assert.deepEqual(targets,[160,80]);
  choose('auto');gap(40);gap(72);
  device.settingsPaused=true;gap(73);
  device.settingsPaused=false;device.document.hidden=true;gap(74);
  assert.deepEqual(targets,[160,80,120]);
  device.document.hidden=false;gap(75);
  assert.deepEqual(targets,[160,80,120,160]);
  assert.deepEqual(updates,targets);
  assert.equal(device.Module.audioBufferMs,160);
  assert.equal(device.Module.ENV.PS2_AUDIO_BUFFER_MS,'160');
  assert.equal(prefs.get('ps2web-audio-buffer'),'auto');
  const lead=[];
  device.Module._ps2web_restore_lead=enabled=>lead.push(enabled);
  device.Module.audioQueuedMs=()=>180;
  device.primeRestoredAudio();
  assert.deepEqual(lead,[]);
  assert.equal(device.Module.audioBufferMs,160,'live play keeps its current latency');
  device.settingsPaused=true;
  device.primeRestoredAudio();
  assert.equal(device.Module.audioBufferMs,200);
  assert.deepEqual(lead,[1]);
  assert.match(detail.textContent,/Quick load/);
  device.Module.onRestoreAudio();
  device.Module.audioQueuedMs=()=>80;
  for(let i=0;i<43;i++) device.Module.onRestoreAudio();
  assert.equal(device.Module.audioBufferMs,200,'initial worklet drain keeps the video reserve');
  device.Module.onRestoreAudio();
  assert.equal(device.Module.audioBufferMs,160,'restore the adaptive target from before quick load');
  assert.equal(device.Module.onRestoreAudio,null);
  assert.deepEqual(lead,[1,0]);

  choose('auto');
  device.Module.running=false;
  device.primeRestoredAudio();
  assert.equal(device.Module.ENV.PS2_AUDIO_BUFFER_MS,'200');
  device.Module.running=true;
  device.settingsPaused=false;
  device.Module.onRestoreAudio();
  assert.equal(device.Module.ENV.PS2_AUDIO_BUFFER_MS,'200','do not trim during initial fill');
  device.Module.audioQueuedMs=()=>180;
  for(let i=0;i<151;i++) device.Module.onRestoreAudio();
  assert.equal(device.Module.audioBufferMs,199);
  for(let i=0;i<39*8;i++) device.Module.onRestoreAudio();
  assert.equal(device.Module.audioBufferMs,160);
  assert.equal(device.Module.onRestoreAudio,null);
  assert.deepEqual(updates,targets);
  assert.equal(prefs.get('ps2web-audio-buffer'),'auto');

  // Replay the queue drain around fields 9931–9934. Waiting for 160 ms
  // allowed the next two submissions to land in a single refresh.
  device.settingsPaused=true;
  device.primeRestoredAudio();
  device.Module.audioQueuedMs=()=>310;
  for(let i=0;i<89;i++) device.Module.onRestoreAudio();
  for(const ms of [228,220,204,189]){
    device.Module.audioQueuedMs=()=>ms;
    device.Module.onRestoreAudio();
    assert.equal(device.Module.audioBufferMs,200);
  }
  device.Module.audioQueuedMs=()=>169;
  device.Module.onRestoreAudio();
  assert.equal(device.Module.audioBufferMs,160);
  assert.equal(device.Module.onRestoreAudio,null);
  assert.deepEqual(lead,[1,0,1,0,1,0]);
  lead.length=0;

  device.settingsPaused=true;
  device.primeRestoredAudio();
  choose('80');
  assert.deepEqual(lead,[1,0], 'manual selection ends the restore queue');
  assert.equal(device.Module.onRestoreAudio,null);
  device.primeRestoredAudio();
  assert.equal(device.Module.audioBufferMs,80,'a fixed target survives quick load');

}

// Exercise the same startup defaults as the player. Explicit replay
// settings and fixed sound modes must retain their own catch-up policy.
{
  const code=shell.slice(shell.indexOf("    for (const [key, value] of params) if (key.startsWith('PS2_'))"),
                         shell.indexOf("    Module.addRunDependency('gpu')"));
  for (const [seasonEdition,audioBuffer,override,expected] of [
    [true,'auto',null,'4'], [false,'auto',null,undefined],
    [true,'120',null,undefined], [true,'auto','0','0'], [true,'auto','8','8']
  ]) {
    const Module={ENV:{}};
    const params=new URLSearchParams();
    if (override!==null) params.set('PS2_WEB_CATCHUP_MS',override);
    vm.runInNewContext(code,{Module,seasonEdition,audioBuffer,params,scale:'1',targetMs:120});
    assert.equal(Module.ENV.PS2_WEB_CATCHUP_MS,expected);
  }
}

// The transition queue is one-shot and only raises the producer limit.
// Verify both its normal lifetime and every early exit without a game.
{
  const controls=shell.slice(shell.indexOf('const audioBufferSelect ='),shell.indexOf('// One quick save'));
  const selector={addEventListener(_,fn){this.change=fn;}};
  const targets=[], lead=[];
  let gpu=0, queued=180;
  const Module={running:true,ENV:{},_ps2web_audio_target:ms=>targets.push(ms),
    _ps2web_restore_lead:on=>lead.push(on),audioQueuedMs:()=>queued,_ps2web_gpu_ms:()=>gpu};
  const device=vm.createContext({Module,params:new URLSearchParams(),seasonEdition:true,room:null,
    guestRoom:null,settingsPaused:false,node:null,document:{hidden:false,
      getElementById:id=>id==='audio-buffer'?selector:{}},localStorage:{getItem(){},setItem(){}}});
  vm.runInContext(controls,device);
  // During quick-load startup an incomplete audio queue is expected.
  // The worklet keeps its full target while only the producer changes.
  Module.discBlocks=new Map([[0,true]]);
  device.settingsPaused=true;
  device.primeRestoredAudio();
  device.settingsPaused=false;
  for (const ms of [85,95,138,165,185,210]) {
    queued=ms;
    Module.onRestoreAudio();
    device.paceRestoredGame();
    assert.equal(Module.audioBufferMs,200);
  }
  assert.deepEqual(targets,[200,100,140,200]);
  queued=160;
  for(let i=6;i<45;i++)Module.onRestoreAudio();
  assert.equal(Module.onRestoreAudio,null);
  assert.equal(targets.at(-1),160);
  Module.endSceneReserve();
  Module.discBlocks=null;
  lead.length=targets.length=0;
  const frame=cost=>{gpu+=cost;Module.onSceneFrame?.();};
  const frames=(n,cost)=>{for(let i=0;i<n;i++)frame(cost);};
  const begin=()=>{
    device.settingsPaused=true;
    device.primeRestoredAudio();
    device.settingsPaused=false;
    queued=160;
    for(let i=0;i<45;i++)Module.onRestoreAudio();
    assert.equal(targets.at(-1),160);
    lead.length=targets.length=0;
    frames(25,9);
  };
  begin();
  frames(9,1);
  assert.deepEqual(lead,[]);
  frame(1);
  assert.deepEqual(lead,[1]);
  frames(2,1);
  assert.deepEqual(targets,[],'no early catch-up when the queue is still filling');
  queued=210;
  frames(45,1);
  assert.deepEqual(targets,[200]);
  frame(1);
  assert.deepEqual(lead,[1,0]);
  assert.deepEqual(targets,[200,160]);
  assert.equal(Module.onSceneFrame,null);
  for (const stop of [()=>frame(8),()=>Module.sceneInput(),()=>Module.endSceneReserve()]) {
    begin();frames(10,1);queued=220;frame(1);stop();
    assert.deepEqual(lead,[1,0]);
    assert.deepEqual(targets,[200,160]);
    assert.equal(Module.sceneInput,null);
  }
  begin();frames(10,1);queued=215;frames(10,1);
  queued=185;frame(1);
  assert.deepEqual(targets,[200,160],'release audio headroom as the reserve drains');
  assert.deepEqual(lead,[1],'allow pending video to reach the display');
  queued=210;frames(40,1);
  assert.deepEqual(targets,[200,160],'no second audio boost after the initial fill');
  begin();queued=80;frames(30,1);
  assert.deepEqual(lead,[]);
  begin();frames(1200,8);
  assert.equal(Module.onSceneFrame,null);
  Module.submittedField=100;
  Module._ps2web_frames=()=>100;
  const pace=n=>{for(let i=0;i<n;i++)device.paceRestoredGame();};
  // A fast drain followed by a refill can cross both thresholds inside
  // the first eight fields. Exercise the same callback order as onFrame.
  const transition=q=>{queued=q;frame(1);pace(1);};
  begin();frames(9,1);
  transition(115);transition(125);transition(205);
  assert.deepEqual(targets,[128,140,200],'refill must supersede the drain target');
  transition(190);transition(205);
  assert.deepEqual(targets,[128,140,200,160],'release once even on an immediate rebound');
  Module.sceneInput();
  assert.deepEqual(lead,[1,0]);
  assert.equal(Module.onSceneFrame,null);
  // The scene watcher has a field budget. It may expire before the
  // sound queue has recovered. Raising the target to 160 at 102 ms
  // would let the producer overtake a pending display acknowledgement.
  begin();queued=102;pace(1);frames(1175,8);
  assert.equal(Module.onSceneFrame,null);
  pace(30);
  assert.deepEqual(targets,[128],'retain the lower target across watcher expiry');
  queued=120;pace(2);
  queued=139;pace(5);
  assert.deepEqual(targets,[128,140]);
  queued=140;pace(1);
  assert.deepEqual(targets,[128,140,160],'restore the full target after recovery');
  targets.length=0;
  queued=130;pace(1);
  assert.deepEqual(targets,[]);
  queued=123;pace(2);
  queued=132;pace(2);
  assert.deepEqual(targets,[140],'protect a pending refresh during a later stall');
  queued=119;pace(1);
  queued=126;pace(1);
  queued=140;pace(1);
  assert.deepEqual(targets,[140,128,140,160],'recover live playback in stages');
  begin();queued=100;pace(1);Module.endSceneReserve();
  device.room={};pace(1);device.room=null;
  assert.deepEqual(targets,[128,160],'shared sessions cancel any remaining adjustment');
  begin();queued=94;pace(3);
  assert.deepEqual(targets,[120],'below 95 ms, protect sound from starvation');
  queued=95;pace(3);
  assert.deepEqual(targets,[120,128],'recover producer headroom at 95 ms');
  targets.length=0;
  queued=94;pace(1);
  assert.deepEqual(targets,[120],'a renewed drain lowers the threshold');
  targets.length=0;
  queued=110;pace(3);
  assert.deepEqual(targets,[128],'reduce the catch-up threshold during a drain');
  queued=120;pace(1);
  assert.deepEqual(targets,[128,140]);
  queued=160;pace(16);
  assert.deepEqual(targets,[128,140,160],'do not compete with the transition reserve');
  Module.endSceneReserve();
  targets.length=0;
  pace(11);
  Module.submittedField=99;pace(1);
  Module.submittedField=100;pace(11);
  assert.deepEqual(targets,[],'a producer lead restarts the observation period');
  pace(2);
  assert.deepEqual(targets,[176]);
  queued=144;pace(1);
  assert.deepEqual(targets,[176,160]);
  queued=160;pace(12);
  device.room={};pace(15);device.room=null;
  assert.deepEqual(targets,[176,160,176,160],'sharing restores the normal target');
  pace(12);device.document.hidden=true;pace(1);device.document.hidden=false;
  assert.deepEqual(targets.slice(-2),[176,160]);
  pace(12);
  selector.value='80';selector.change();pace(15);
  assert.deepEqual(targets.slice(-2),[176,80],'manual selection wins immediately');
  selector.value='auto';selector.change();
  begin();device.room={};frame(1);device.room=null;
  assert.equal(Module.onSceneFrame,null);
  begin();
  for(let i=0;i<40;i++){Module.sceneInput();frame(1);}
  assert.deepEqual(lead,[]);
  frames(10,1);queued=210;frame(1);
  selector.value='80';selector.change();
  assert.deepEqual(lead,[1,0]);
  assert.deepEqual(targets,[200,160,80]);
  assert.equal(Module.onSceneFrame,null);
}

// Exercise real lifecycle handlers: suspension releases producer pacing,
// resume discards stale PCM and a failed resume can be retried.
const lifecycle = shell.slice(shell.indexOf('let audio = null, node = null;'), shell.indexOf('async function startAudio()'));
const ring = new Uint32Array(new SharedArrayBuffer(16)); ring.set([5000, 1000, 16384, 1]);
const events = new Map(); let resumes = 0, resets = 0, fail = false;
const context = vm.createContext({ Uint32Array, Atomics,
  window: { addEventListener: (name, fn) => events.set(name, fn) },
  document: { hidden: false, addEventListener: (name, fn) => events.set(name, fn) },
  Module: { HEAPU8: { buffer: ring.buffer }, _ps2web_audio_ring: () => 0 },
  console: { warn() {} },
  device: { state: 'suspended', async resume() { ++resumes; if (fail) throw Error('device unavailable'); this.state = 'running'; } },
  output: { port: { postMessage() { ++resets; } } },
});
vm.runInContext(lifecycle + '\naudio = device; node = output;', context);
vm.runInContext('audioStateChanged()', context);
assert.equal(ring[3], 0, 'suspension releases audio pacing');
await events.get('pointerdown')();
assert.equal(resumes, 1); assert.equal(resets, 1); assert.equal(ring[1], 5000);
await events.get('keydown')(); assert.equal(resumes, 1, 'running audio is not restarted');
context.device.state = 'suspended'; fail = true;
await events.get('keydown')(); fail = false;
await events.get('keydown')(); assert.equal(resumes, 3, 'failed recovery permits a retry');
console.log('Browser audio: prebuffer, exact PCM, stereo, starvation, recovery and counter wrap passed');

// The 60 Hz option changes device timing without dropping game samples.
{
  const clock = shell.slice(shell.indexOf('const displayRate ='), shell.indexOf('const workletSource ='));
  function open(season, saved, fail) {
    const controls = {'display-clock':{hidden:true}, 'display-rate-detail':{},
      'display-rate':{value:'native', addEventListener(type, fn){this.change=fn;}}};
    const requests = [];
    const env = vm.createContext({seasonEdition:season,document:{getElementById:id=>controls[id]},
      localStorage:{getItem:()=>saved, setItem:(_,v)=>{saved=v;}},
      AudioContext:class {
        constructor({sampleRate}) {
          requests.push(sampleRate);
          if (fail && sampleRate===48048) throw Object.assign(Error('unavailable'),{name:fail});
          this.sampleRate=sampleRate;
        }
      }});
    vm.runInContext(clock,env);
    const rate = vm.runInContext('openPlaybackContext().sampleRate',env);
    assert.equal(controls['display-clock'].hidden,!season);
    assert.ok(controls['display-rate'].disabled);
    return {requests,rate,controls};
  }
  assert.equal(open(true,null).rate,48048);
  assert.equal(open(true,'native').rate,48000);
  assert.equal(open(false,'sync').rate,48000);
  assert.equal(open(true,'sync').rate,48048);
  const fallback=open(true,'sync','NotSupportedError');
  assert.deepEqual(fallback.requests,[48048,48000]);
  assert.match(fallback.controls['display-rate-detail'].textContent,/unavailable/);
  assert.throws(()=>open(true,'sync','SecurityError'),/unavailable/);
  const s=session(0xfffff000,80,false,48048);
  s.push(4096);
  for(let i=0;i<1502;i++) {
    s.push(128);
    const [left,right]=s.render();
    if (i>1) {assert.ok(left.every(x=>x===.5));assert.ok(right.every(x=>x===-.25));}
  }
  assert.equal((s.ring[0]-s.ring[1])>>>0,4096);
  assert.equal(s.processor.port.messages.length,4);
  for(const [i,msg] of s.processor.port.messages.entries()){
    assert.equal(msg.sampleRate,48048);
    assert.equal(msg.renderedFrames,Math.ceil(48048*(i+1)/128)*128);
    assert.equal(msg.missingPcmFrames,0);
  }
}
