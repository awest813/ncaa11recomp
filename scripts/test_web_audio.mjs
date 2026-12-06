// Exercise the shipped AudioWorklet with synthetic PCM; no game data or browser required.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const shell = fs.readFileSync(new URL('../web/shell.html', import.meta.url), 'utf8');
const source = shell.match(/const workletSource = `([\s\S]*?)`;/)?.[1];
assert.ok(source, 'embedded AudioWorklet is present');
let Processor;
vm.runInNewContext(source, {
  AudioWorkletProcessor: class {
    constructor() { this.port = { messages: [], postMessage(value) { this.messages.push(value); } }; }
  },
  registerProcessor(name, processor) { assert.equal(name, 'ps2-output'); Processor = processor; },
});

function session(counter = 0) {
  const capacity = 16384;
  const buffer = new SharedArrayBuffer(20 + capacity * 4);
  const ring = new Uint32Array(buffer, 0, 4);
  const samples = new Int16Array(buffer, 16, capacity * 2);
  const pause = new Uint32Array(buffer, 16 + capacity * 4, 1);
  ring.set([counter, counter, capacity, 0]);
  const processor = new Processor({ processorOptions: { buffer, base: 0 } });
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
