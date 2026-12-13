// Run the actual browser persistence coordinator with delayed/failing IDBFS.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const shell = fs.readFileSync(new URL('../web/shell.html', import.meta.url), 'utf8');
const begin = shell.indexOf('let cardTimer =');
const end = shell.indexOf("document.getElementById('export-card')", begin);
assert.ok(begin >= 0 && end > begin);
const source = shell.slice(begin, end);
function cardElements() {
  const status = {}, button = { addEventListener(type, fn) { this[type] = fn; } };
  return { status, button, get: id => id === 'sync-card' ? button : status };
}
function session() {
  const controls = cardElements();
  let now = 0, serial = 0, active = 0, calls = 0, throwNext = false;
  const timers = new Map(), replies = [], notes = [], events = new Map();
  const context = vm.createContext({
    setTimeout(fn, ms) { const id = ++serial; timers.set(id, { at: now + ms, fn }); return id; },
    clearTimeout(id) { timers.delete(id); },
    console: { warn() {} }, note: text => notes.push(text),
    window: { addEventListener: (name, fn) => events.set(name, fn) },
    document: { getElementById: controls.get, hidden: true, addEventListener: (name, fn) => events.set(name, fn) },
    FS: { syncfs(populate, callback) {
      assert.equal(populate, false);
      ++calls;
      if (throwNext) { throwNext = false; throw new Error('storage unavailable'); }
      ++active;
      assert.equal(active, 1, 'storage writes must not overlap');
      replies.push(error => { --active; callback(error); });
    } },
  });
  vm.runInContext(source, context);
  return {
    store: callback => context.storeCard(callback), notes, events, controls,
    get calls() { return calls; },
    throwNext() { throwNext = true; },
    reply(error = null) { assert.ok(replies.length); replies.shift()(error); },
    advance(ms) {
      const until = now + ms;
      for (let steps = 0; ; ++steps) {
        assert.ok(steps < 100, 'retry must not spin');
        const next = [...timers].sort((a, b) => a[1].at - b[1].at)[0];
        if (!next || next[1].at > until) break;
        now = next[1].at; timers.delete(next[0]); next[1].fn();
      }
      now = until;
    },
  };
}

{
  const s = session();
  s.store();
  assert.equal(s.controls.button.disabled, false);
  s.controls.button.click();
  assert.equal(s.calls, 1);
  assert.equal(s.controls.button.disabled, true);
  s.reply(Error('quota'));
  assert.match(s.controls.status.textContent, /Retrying/);
  s.controls.button.click();
  s.reply();
  assert.match(s.controls.status.textContent, /Saved in this browser/);
  assert.equal(s.controls.button.disabled, true);
  s.advance(2000);
  assert.equal(s.calls, 2, 'manual sync cancels the queued retry');
}
{
  const s = session(); let reloads = 0;
  s.store(() => ++reloads); s.advance(300); s.reply(new Error('quota exceeded'));
  assert.equal(reloads, 0, 'failed storage must not reload and discard the in-memory card');
  assert.ok(s.notes.some(note => note.includes('not saved')));
  s.advance(1000); assert.equal(s.calls, 2); s.reply();
  assert.equal(reloads, 1, 'retry releases the import continuation only after success');
}
{
  const s = session(); const completed = [];
  s.store(() => completed.push('import')); s.advance(100);
  s.store(() => completed.push('second')); s.store(); s.advance(300);
  assert.equal(s.calls, 1); s.reply();
  assert.deepEqual(completed, ['import', 'second'], 'debouncing retains every continuation');
}
{
  const s = session(); let completed = 0;
  s.store(() => ++completed); s.advance(300);
  s.store(() => ++completed); s.advance(300);
  assert.equal(s.calls, 1, 'a new write waits for an in-flight flush');
  s.reply(); assert.equal(completed, 0, 'newer card bytes must be durable before a reload');
  s.advance(300); assert.equal(s.calls, 2); s.reply();
  assert.equal(completed, 2);
}
{
  const s = session(); let completed = 0;
  s.throwNext(); s.store(() => ++completed); s.advance(300);
  assert.equal(completed, 0); s.advance(1000); s.reply(); assert.equal(completed, 1);
}
{
  const s = session(); let completed = 0;
  s.store(() => ++completed); s.advance(300); s.reply(new Error('offline'));
  for (const delay of [1000, 2000, 4000, 8000, 10000, 10000]) {
    const calls = s.calls;
    s.advance(delay - 1); assert.equal(s.calls, calls);
    s.advance(1); assert.equal(s.calls, calls + 1);
    s.reply(new Error('offline'));
  }
  assert.equal(completed, 0);
  s.advance(10000); s.reply(); assert.equal(completed, 1, 'bounded backoff eventually recovers');
}
{
  const s = session(); let completed = 0;
  s.store(() => { ++completed; s.store(() => ++completed); });
  s.advance(300); s.reply(); assert.equal(completed, 1);
  s.advance(300); s.reply(); assert.equal(completed, 2, 'completion may queue another write');
}
{
  const s = session(); s.store();
  s.events.get('visibilitychange')();
  assert.equal(s.calls, 1, 'backgrounding immediately flushes a pending save');
  let prevented = false;
  const event = { preventDefault() { prevented = true; } };
  s.events.get('beforeunload')(event);
  assert.ok(prevented, 'leaving while storage is pending requests browser protection');
  s.reply(); prevented = false;
  s.events.get('beforeunload')(event);
  assert.equal(prevented, false, 'durable saves do not interfere with leaving');
}
{
  const timers = [], replies = [], dependencies = new Set(); let calls = 0;
  const context = vm.createContext({
    document: { getElementById: cardElements().get, addEventListener() {} }, window: { addEventListener() {} },
    console: { warn() {} }, statusEl: {}, CARD_DIR: '/card', IDBFS: {},
    setTimeout: fn => timers.push(fn),
    Module: { addRunDependency: key => dependencies.add(key), removeRunDependency: key => dependencies.delete(key) },
    FS: { mkdir() {}, mount() {}, syncfs(populate, callback) { assert.equal(populate, true); ++calls; replies.push(callback); } },
  });
  vm.runInContext(source, context); context.restoreCardStorage();
  replies.shift()(Error('read failed'));
  assert.ok(dependencies.has('card'), 'read failure must not start with an empty card');
  timers.shift()(); assert.equal(calls, 2); replies.shift()(null);
  assert.equal(dependencies.size, 0, 'successful retry releases startup');
}
console.log('Browser card debounce, serialized writes, failure retry and durable reload checks passed');
