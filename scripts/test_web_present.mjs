// Reproduce delayed browser acknowledgements using the shipped EM_JS bodies.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const host = fs.readFileSync(new URL('../host/web.cpp', import.meta.url), 'utf8');
const callbacks = [], messages = [], submitted = [];
const Module = {onFrame(field) { submitted.push(field); }};
class MessageChannel {
  port1 = {};
  port2 = {postMessage: data => messages.push(() => this.port1.onmessage({data}))};
}
const context = vm.createContext({
  Module, MessageChannel, requestAnimationFrame: fn => callbacks.push(fn),
});
function body(name) {
  const at = host.indexOf(', ' + name + ', (');
  assert.ok(at >= 0);
  return host.slice(host.indexOf('{', at) + 1, host.indexOf('\n});', at));
}
const submit = vm.runInContext('(field => {' + body('ps2web_frame_done') + '})', context);
const wait = vm.runInContext('(async () => {' + body('ps2web_wait_shown') + '})', context);

let initialWaits = 0;
Module.bufferFirstFrame = async () => { initialWaits++; };
await wait(); // first frame
submit(101);
callbacks.shift()();
// The emulation loop may bypass one wait while the audio queue is low.
// Field 102 is already pending when the acknowledgement for 101 arrives.
submit(102);
const pending = wait();
messages.shift()();
assert.equal(Module.shownPending, true, 'old refresh released the new field');
assert.equal(Module.shownWaiters.length, 1);
callbacks.shift()();
messages.shift()();
await pending;
assert.equal(Module.shownPending, false);
await wait();

// Restoring a save can reuse a field number. Also cover two callbacks
// in one animation tick and multiple waiters on the same submission.
submit(101);
submit(101);
const both = Promise.all([wait(), wait()]);
callbacks.shift()();
callbacks.shift()();
messages.shift()();
assert.equal(Module.shownPending, true);
assert.equal(Module.shownWaiters.length, 2);
messages.shift()();
await both;
assert.equal(Module.shownPending, false);
assert.equal(Module.shownWaiters.length, 0);
assert.deepEqual(submitted, [101, 102, 101, 101]);
console.log('Presentation acknowledgements survive delayed messages and reused field numbers');

assert.equal(initialWaits, 1, 'initial buffering never delays later presentations');
const shell = fs.readFileSync(new URL('../web/shell.html', import.meta.url), 'utf8');
const first = shell.slice(shell.indexOf('async function bufferFirstFrame()'),shell.indexOf('async function startAudio()'));
function startup(customize = () => {}, stalled = false) {
  const lead = [];
  let time = 0;
  const ctx = {
    audioBuffer:'auto', audio:{state:'running'}, settingsPaused:false, document:{hidden:false},
    performance:{now:()=>time}, setTimeout:(fn,ms)=>{time+=ms; fn();},
    Module:{running:true, discBlocks:new Map([[25*262144,true],[26*262144,true]]),
      _ps2web_frames:()=>stalled ? 1 : 1+Math.floor(time/6),
      _ps2web_restore_lead:n=>lead.push(n)}
  };
  customize(ctx);
  const run = vm.runInNewContext(first+';bufferFirstFrame',ctx);
  return {run,lead,elapsed:()=>time};
}
for (const change of [
  ctx=>{ctx.Module.startStateFile='/startup.state';},
  ctx=>{ctx.audioBuffer='120';},
  ctx=>{ctx.audio.state='suspended';},
  ctx=>{ctx.settingsPaused=true;},
  ctx=>{ctx.document.hidden=true;},
  ctx=>{ctx.Module.discBlocks.delete(26*262144);},
  ctx=>{ctx.Module.discBlocks=null;}
]) {
  const test=startup(change);
  await test.run();
  assert.deepEqual(test.lead,[]);
  assert.equal(test.elapsed(),0);
}
for (const stalled of [false,true]) {
  const test=startup(undefined,stalled);
  await test.run();
  assert.equal(test.elapsed(),stalled ? 48 : 18);
  assert.deepEqual(test.lead,[1,0]);
}
const failed=startup(ctx=>{ctx.Module._ps2web_frames=()=>{throw Error('worker stopped');};});
await assert.rejects(failed.run(),/worker stopped/);
assert.deepEqual(failed.lead,[1,0]);
console.log('Cold boot buffer ends on time, restores normal input lead and skips quick saves');
