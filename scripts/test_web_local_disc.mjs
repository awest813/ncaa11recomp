import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const script = new vm.Script(readFileSync(new URL('../web/local_disc.js', import.meta.url), 'utf8'));
script.runInNewContext({}); // No handler on the main thread.
class WorkerGlobalScope {
  addEventListener(type, listener, capture) {
    assert.equal(type, 'message');
    assert.equal(capture, true);
    this.receive = listener;
  }
}
class FileReaderSync {
  readAsArrayBuffer(slice) { return slice.buffer; }
}
class Blob {
  slice(offset, end) {
    assert.equal(offset, 0x81000000);
    assert.equal(end, offset + 4);
    return new Uint8Array([1, 3, 5, 7]);
  }
}
function worker(sync) {
  const self = new WorkerGlobalScope(), Module = {};
  script.runInNewContext({ WorkerGlobalScope, self, Module, Blob, FileReaderSync: sync });
  self.receive({data: {cmd: 2}}); // The normal pthread run message must pass through.
  assert.equal(Module.readLocalDisc, undefined);
  let handled = false;
  const file = new Blob();
  self.receive({data: {cmd: 'ps2web-local-disc', file}, stopImmediatePropagation() { handled = true; }});
  assert.ok(handled);
  return {Module, file};
}
assert.equal(worker(undefined).Module.readLocalDisc, undefined);
const {Module, file} = worker(FileReaderSync);
const target = new Uint8Array(new SharedArrayBuffer(8));
assert.equal(Module.readLocalDisc(0x81000000, 4, target.subarray(2, 6)), true);
assert.deepEqual([...target], [0,0,1,3,5,7,0,0]);
target.fill(0);
file.slice = () => new Uint8Array([8,9]);
assert.equal(Module.readLocalDisc(0, 4, target), false);
file.slice = () => { throw Error('file changed'); };
assert.equal(Module.readLocalDisc(0, 4, target), false);
assert.ok(target.every(value => value === 0));
console.log('Local ISO worker routing, large offsets, bounded copy, unsupported and failed reads passed');

const shell = readFileSync(new URL('../web/shell.html', import.meta.url), 'utf8');
const start = shell.indexOf('function createDiscReadAhead(');
const create = new vm.Script('(' + shell.slice(start, shell.indexOf('\n}', start) + 2) + ')');
const chunk = 256 * 1024;
const calls = [], storage = new Map();
let flush, fail = false;
const make = create.runInNewContext({
  localStorage: {getItem: key => storage.get(key), setItem: (key, value) => storage.set(key, value)},
  setTimeout(fn) { flush = fn; return 1; },
  async readDiscBytes(file, url, offset, size) {
    calls.push(offset / chunk);
    if (fail && offset === chunk) { fail = false; throw Error('transient'); }
    return new Uint8Array(size).fill(file.tag);
  }
});
const iso = {size: 3 * chunk + 7, tag: 1};
const learn = make(iso, 'game', true);
for (const i of [0,1,2,3]) await learn(i * chunk, i === 3 ? 7 : chunk);
flush();
assert.deepEqual([...storage.values()], ['[0,1,2,3]']);
calls.length = 0;
const predict = make({...iso, tag: 2}, 'game', true);
fail = true;
await predict(0, chunk);
assert.deepEqual(calls, [0,1,2,3]);
assert.equal((await predict(chunk, chunk))[0], 2);
assert.equal((await predict(2 * chunk, chunk))[0], 2);
assert.equal((await predict(3 * chunk, 7)).length, 7);
assert.deepEqual(calls, [0,1,2,3,1]);
await make(iso, 'game', false)(0, chunk);
assert.equal(calls.length, 6);
assert.equal(create.runInNewContext({})(iso, 'game', false), null);
console.log('Disc prediction, selected file isolation, failed prefetch retry and final short chunk passed');
const key = [...storage.keys()][0];
storage.set(key, JSON.stringify([0, -1, 1.5, 4, '2', null, 3]));
calls.length = 0;
await make(iso, 'game', true)(0, chunk);
assert.deepEqual(calls, [0,3], 'ignore invalid and out-of-disc predictions');
storage.set(key, 'broken');
assert.equal(make(iso, 'game', true), null);

const lineupStart = shell.indexOf('function createLineupReader(');
const lineup = new vm.Script('(' + shell.slice(lineupStart, shell.indexOf('\n}',lineupStart)+2) + ')');
const batches = [], misses = [];
const reader = lineup.runInNewContext({
  async readDiscBytes(file, url, offset, length) {
    const n = offset / chunk;
    batches.push([n,length/chunk]);
    if (n===8215) throw Error('unavailable');
    if (n===8301) return new Uint8Array(1);
    const bytes = new Uint8Array(length);
    for (let i=0; i<length; i+=chunk) bytes[i] = file.tag + i/chunk;
    return bytes;
  },
});
const fallback = async (offset,size) => { misses.push([offset,size]); return new Uint8Array(size); };
const first = reader({size:8304*chunk,tag:10},fallback);
const second = reader({size:2901*chunk,tag:40},fallback);
await new Promise(resolve => setImmediate(resolve));
assert.deepEqual(batches,[[2894,7],[8215,23],[8301,3],[2894,7]]);
assert.equal((await first(2894*chunk,chunk))[0],10);
assert.equal((await first(2900*chunk,chunk))[0],16);
assert.equal((await second(2900*chunk,chunk))[0],46);
assert.equal(misses.length,0);
for (const n of [2893,2901,8215,8303]) await first(n*chunk,chunk);
await first(2894*chunk,4);
assert.deepEqual(misses,[[2893*chunk,chunk],[2901*chunk,chunk],[8215*chunk,chunk],[8303*chunk,chunk],[2894*chunk,4]]);
console.log('Lineup prefetch boundaries, failed and short reads, file isolation and fallback passed');

batches.length = misses.length = 0;
const voiced = reader({size:8304*chunk,tag:20},fallback,true);
await new Promise(resolve => setImmediate(resolve));
const speech = batches.slice(3);
assert.equal(speech.reduce((total,[,length])=>total+length,0),30);
for (const [start,length] of speech) {
  for (const n of [start,start+length-1]) {
    const bytes = await voiced(n*chunk,chunk);
    assert.equal(bytes.length,chunk);
    assert.equal(bytes[0],20+n-start);
  }
}
assert.equal(misses.length,0);
await voiced(6864*chunk,chunk);
await voiced(6847*chunk,64);
await first(6847*chunk,chunk);
assert.deepEqual(misses,[[6864*chunk,chunk],[6847*chunk,64],[6847*chunk,chunk]]);
console.log('Speech prefetch memory bound, block edges, short requests and opt-out passed');

// Worker delivery must not depend on FileReaderSync or expose other ISO ranges.
const shared = new Map();
const asyncCache = reader({size:8304*chunk,tag:37},fallback,true,shared);
await new Promise(resolve => setImmediate(resolve));
assert.equal(shared.size,37); // seven face chunks plus 30 speech, two failed archives
assert.equal(shared.has(8215*chunk),false);
assert.equal(shared.has(8301*chunk),false);
const offset=6854*chunk;
const block=await asyncCache(offset,chunk);
assert.equal(block,shared.get(offset));
assert.ok(block.buffer instanceof SharedArrayBuffer || Object.prototype.toString.call(block.buffer)==='[object SharedArrayBuffer]');
const context={self:new WorkerGlobalScope(), WorkerGlobalScope, Module:{}, Blob};
script.runInNewContext(context);
const deliver=blocks=>context.self.receive({data:{cmd:'ps2web-local-disc',blocks,file:null},stopImmediatePropagation(){}});
deliver(structuredClone(shared));
const copy=new Uint8Array(new SharedArrayBuffer(chunk));
const fast=context.Module.readLocalDisc;
assert.ok(fast(offset,chunk,copy));
assert.deepEqual(copy,new Uint8Array(block));
copy[0]=0;
assert.equal(block[0],44);
assert.equal(fast(offset+1,chunk,copy),false);
assert.equal(fast(offset,chunk-1,copy),false);
assert.equal(fast(offset,chunk,copy.subarray(1)),false);
assert.equal(fast(8215*chunk,chunk,copy),false);
assert.equal(copy[0],0);
deliver(null);
assert.equal(context.Module.readLocalDisc,undefined);
console.log('Shared worker cache, disc replacement, size checks and async fallback passed');

const bootBlocks=new Map();
const bootReader=reader({size:8304*chunk,tag:37},fallback,false,bootBlocks,true);
await new Promise(resolve=>setImmediate(resolve));
for (const id of [25,26,27,28,2871,2872]) {
  assert.equal(shared.has(id*chunk),false);
  assert.equal(bootBlocks.get(id*chunk)?.length,chunk);
  assert.equal(await bootReader(id*chunk,chunk),bootBlocks.get(id*chunk));
}
assert.equal(bootBlocks.has(29*chunk),false);
assert.equal(bootBlocks.has(2873*chunk),false);
assert.equal(bootBlocks.size,7+6);
console.log('Cold boot sectors stay bounded and separate from quick-load data');
