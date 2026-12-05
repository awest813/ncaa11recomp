import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const sourceAt = process.argv.indexOf('--shell');
const builtAt = process.argv.indexOf('--built-html');
const path = builtAt >= 0 ? process.argv[builtAt + 1] : sourceAt >= 0 ? process.argv[sourceAt + 1] : new URL('../web/shell.html', import.meta.url);
const shell = fs.readFileSync(path, 'utf8').replaceAll('\0', '\ufffd');
const find = (pattern, from = 0) => {
  const match = pattern.exec(shell.slice(from));
  assert.ok(match, 'missing runtime section: ' + pattern);
  return from + match.index;
};
const elements = new Map();
const element = id => {
  if (!elements.has(id)) elements.set(id, { textContent: '', hidden: false, disabled: false,
    style: {}, listeners: new Map(), addEventListener(type, fn) { this.listeners.set(type, fn); } });
  return elements.get(id);
};
let panelRemoved = false, released = 0, published = 0, rejected = '', reloads = 0;
const pauseCalls = [];
const launchIds = new Set(['start', 'help', 'launch-progress', 'launch-retry']);
const events = new Map();
const context = vm.createContext({ URL, console, clearTimeout,
  document: { getElementById: id => panelRemoved && launchIds.has(id) ? null : element(id) },
  window: { addEventListener: (type, fn) => events.set(type, fn) },
  location: { href: 'http://localhost/player/ps2web.html', reload() { ++reloads; } },
  Module: { running: true, hasFrame: true, _ps2web_pause: value => pauseCalls.push(value) },
  menu: { hidden: false }, guestRoom: null, room: null, settingsPaused: true,
  statusEl: element('status'), statsEl: element('stats'),
  reportButton: element('report'), reloadPlayerButton: element('reload-player'),
  saveStateButton: element('save-state'), loadStateButton: element('load-state'),
  inviteButton: element('invite'), noteTimer: 0, noteRestore: '', launcherFailure: false, launcherRuntimeReady: true,
  inputReady: true, fresh: true, frames: 60, shown: 60, last: 0, haltReason: '',
  statePending: { reject(error) { rejected = error.message; } },
  releaseInput() { assert.equal(context.inputReady, false, 'stop native polling before releasing UI controls'); ++released; },
  setStateBusy() {}, publishInput() { ++published; }, performance: { now: () => 50 },
});
const run = code => vm.runInContext(code, context);
run(shell.slice(find(/function\s+syncSettingsPause\s*\(/), find(/function\s+positionMenu\s*\(/)));
context.settingsPaused = false;
element('status').textContent = 'Running';
run('syncSettingsPause()');
assert.equal(element('status').textContent, 'Paused');
context.noteTimer = 1;
context.noteRestore = 'Paused';
element('status').textContent = 'Saving…';
context.menu.hidden = true;
run('syncSettingsPause()');
assert.equal(element('status').textContent, 'Saving…');
assert.equal(context.noteRestore, 'Running', 'temporary notes restore the current execution status');
assert.deepEqual(pauseCalls.splice(0), [1, 0]);
context.settingsPaused = true;
context.menu.hidden = false;
context.noteTimer = 0;
element('status').textContent = 'Paused';
run(shell.slice(find(/function\s+setStateBusy\s*\(/), find(/async\s+function\s+saveState\s*\(/)));
const haltAt = find(/\bonHalt\s*:/);
const haltEnd = find(/\bonQuickState\s*:/, haltAt);
assert.ok(haltAt >= 0 && haltEnd > haltAt);
run('Object.assign(Module, {' + shell.slice(haltAt, haltEnd) + '});');
element('stats').textContent = '60 fps';
element('reload-player').hidden = true;
context.Module.onHalt('worker stopped');
assert.equal(context.inputReady, false);
assert.equal(released, 1);
assert.match(rejected, /stopped/);
assert.equal(context.statePending, null);
assert.equal(context.Module.running, false);
assert.deepEqual(pauseCalls, [0], 'runtime halt clears the overlay pause');
assert.equal(element('settings-pause-status').hidden, true);
assert.equal(element('stats').textContent, '', 'stopped games cannot display stale FPS');
assert.equal(element('stats').hidden, true);
assert.equal(context.fresh, false);
assert.equal(context.frames, 0);
assert.equal(context.shown, 0);
assert.equal(element('reload-player').hidden, false);
assert.equal(element('report').hidden, false);
assert.match(shell, /<button\b[^>]*\bid=(?:"reload-player"|'reload-player'|reload-player\b)[^>]*\bhidden\b[^>]*>/,
  'the recovery action must exist in the shipped HTML and start hidden');

const frameAt = find(/\bonFrame\s*:/);
const frameEnd = find(/\bnoInitialRun\s*:/, frameAt);
run('Object.assign(Module, {' + shell.slice(frameAt, frameEnd) + '});');
context.Module.onFrame();
assert.equal(context.inputReady, false, 'late queued frame callbacks cannot revive a stopped engine');
assert.equal(published, 0);
context.Module.running = true;
context.Module.hasFrame = false;
context.Module.onFrame();
assert.equal(context.Module.hasFrame, true);
assert.equal(published, 1);

// The launch overlay is gone during play. Error handling must still work and
// disable unsafe file operations without dereferencing removed controls.
panelRemoved = true;
context.Module.onAbort('writeBuffer failed');
assert.match(context.haltReason, /stopped unexpectedly: writeBuffer failed/);
for (const id of ['export-state', 'import-state', 'export-card', 'import-card']) assert.equal(element(id).disabled, true);
context.setStateBusy(false);
assert.equal(element('import-state').disabled, true, 'late save cleanup must not reenable imports after a fatal error');
context.Module.onAbort('secondary failure');
assert.match(context.haltReason, /writeBuffer failed/, 'retain the original failure');

panelRemoved = false;
context.launcherFailure = false;
context.Module.hasFrame = false;
context.Module.running = false;
context.Module.onAbort('initialization failed');
assert.match(context.haltReason, /Player initialization failed/);
assert.equal(element('launch-retry').hidden, false);
assert.match(element('help').textContent, /saved memory card and quick save/);

const errorAt = find(/function\s+onRuntimeError\s*\(/);
const registration = /window\.addEventListener\(\s*(['"])error\1\s*,\s*onRuntimeError\s*\)/.exec(shell.slice(errorAt));
assert.ok(registration);
// The optimizer may fold registration into the next if's comma expression.
// Exercise the emitted function and the unconditional registration separately.
const errorFunction = shell.slice(errorAt, errorAt + registration.index);
run(errorFunction.slice(0, errorFunction.lastIndexOf('}') + 1));
run(registration[0] + ';');
const failures = [];
context.Module.onAbort = reason => failures.push(reason);
context.Module.running = true;
events.get('error')({ filename: 'http://localhost/player/ui.js', message: 'unrelated UI error' });
events.get('error')({ filename: 'http://elsewhere/player/ps2web.js', message: 'unrelated origin' });
assert.deepEqual(failures, []);
events.get('error')({ filename: 'http://localhost/player/ps2web.js?cache=1', error: { message: 'main engine failure' } });
events.get('error')({ filename: 'http://localhost/player/ps2web.html', error: { filename: 'http://localhost/player/ps2web.js', message: 'worker failure' } });
events.get('error')({ filename: 'http://localhost/player/ps2web.wasm', message: 'wasm trap' });
assert.deepEqual(failures, ['main engine failure', 'worker failure', 'wasm trap']);
context.Module.running = false;
events.get('error')({ filename: 'http://localhost/player/ps2web.js', message: 'late failure' });
assert.equal(failures.length, 3);
const launchAt = find(/function\s+updateLaunchState\s*\(/);
run(shell.slice(launchAt, find(/async\s+function\s+readDiscBytes\s*\(/, launchAt)));
context.guestRoom = null;
panelRemoved = true;
run('updateLaunchState()');
const reloadAt = find(/\b(?:const|let|var)\s+reloadPlayerButton\s*=/);
run(shell.slice(reloadAt, find(/\b(?:const|let|var)\s+reportButton\s*=/, reloadAt)));
element('reload-player').listeners.get('click')();
assert.equal(reloads, 1);
console.log('Runtime failure recovery: stopped input/stats, late frames, removed launch panel, engine errors and reload passed');
