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
  seasonEdition: true, audioDiagnostics: {renderedFrames:0,missingPcmFrames:0,underruns:0},
  menu: { hidden: false }, guestRoom: null, room: null, settingsPaused: true, dynastyUpdating: false, watchDynasty: null,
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
Object.assign(context, { audioBuffer:'auto', targetMs:120, cancelDiscCheck: element('cancel-disc-check'), discBusy: false, launcherStarting: false });
run(shell.slice(find(/function\s+updateLaunchState\s*\(/), find(/async function\s+readDiscBytes\s*\(/)));
run(shell.slice(find(/let\s+restoreReserve\s*=/), find(/audioBufferSelect\.value\s*=/)));
run(shell.slice(find(/const\s+playbackHistory\s*=/), find(/function\s+positionMenu\s*\(/)));
Object.assign(context.Module, {_ps2web_gpu_ms:()=>0, _ps2web_idle_ms:()=>0, _ps2web_vu_interpreted:()=>0});
run('playbackRefreshes.push(10, 990, 1030, 2020, 2030, 2040)');
assert.equal(run('lowestRefresh(0, 2100)'), 1, 'detect a dip spanning two reports');
assert.equal(run('lowestRefresh(1030, 2100)'), 2, 'count the right boundary exactly once');
assert.equal(run('lowestRefresh(1030, 3100)'), 0, 'include a stalled final second');
run(`playbackRefreshes.length=0;
  for (let i=1; i<=59; i++) playbackRefreshes.push(i*17-3);
  for (let i=0; i<58; i++) playbackRefreshes.push(1050+i*16);
  playbackRefreshes.push(2020,2101)`);
assert.deepEqual({...run('refreshConsistency(0,2100)')}, {seconds:2, met:1, longest:58});
run(`playbackRefreshes.length=0;
  for (let i=0; i<59; i++) playbackRefreshes.push(10+i*16);
  for (let i=0; i<59; i++) playbackRefreshes.push(1010+i*16+(i===0?12:0))`);
assert.equal(run('rollingBelowTarget(0,2000)'),12,'detect dips even when both whole seconds pass');
element('audio-buffer').value='80';
run(`for (let i=0; i<=11; ++i) recordPlayback(i*1000, i===1?20:60, i===1?19:58,
  {renderedFrames:i*48000,missingPcmFrames:i*480,refillWaitFrames:i*384,underruns:i})`);
assert.equal(element('playback-rates').textContent, 'Submitted 60.0/s · Refresh 58.0/s');
assert.equal(element('playback-audio').textContent, 'Audio gaps 10 · 1.00% missing');
assert.equal(element('playback-refill').textContent, '100 ms missing · 80 ms waiting for audio to refill');
assert.equal(element('playback-advice').hidden,false);
element('audio-buffer').value='auto';
context.menu.hidden = true;
run(`for (let i=12; i<=80; ++i) {
  for (let j=1; j<=60; ++j) playbackRefreshes.push((i-1)*1000 + j*1000/60);
  recordPlayback(i*1000, 60, 60, {renderedFrames:i*48000,missingPcmFrames:i*480,refillWaitFrames:i*384,underruns:i});
}`);
assert.equal(run('playbackRefreshes.length'), 600, 'retain only timestamps inside the ten-second window');
assert.equal(element('playback-rates').textContent, 'Submitted 60.0/s · Refresh 58.0/s', 'no hidden DOM refresh');
context.menu.hidden = false;
context.settingsPaused = false;
element('status').textContent = 'Running';
context.Module.shortRenderWait=true;
run('syncSettingsPause()');
assert.equal(context.Module.shortRenderWait,false,'pause restores the idle render wait');
assert.equal(element('playback-rates').textContent, 'Submitted 60.0/s · Refresh 60.0/s', 'show latest sample on pause');
assert.equal(element('playback-low').textContent, 'Slowest second · 60 updates');
assert.equal(element('playback-rolling').textContent,'59+ updates in 100.0% of rolling seconds');
assert.equal(element('playback-advice').hidden,true);
assert.equal(element('status').textContent, 'Paused');
assert.equal(run('playbackHistory.length'), 0);
assert.equal(element('playback-window').textContent, 'Last 10.0 seconds of play');
context.noteTimer = 1;
context.noteRestore = 'Paused';
element('status').textContent = 'Saving…';
context.menu.hidden = true;
run('syncSettingsPause()');
assert.equal(element('status').textContent, 'Saving…');
assert.equal(context.noteRestore, 'Running', 'temporary notes restore the current execution status');
assert.deepEqual(pauseCalls.splice(0), [1, 0]);
context.dynastyUpdating = true;
run('syncSettingsPause()');
assert.equal(context.settingsPaused, true, 'hold simulation during a schedule update with Menu closed');
context.dynastyUpdating = false;
run('syncSettingsPause()');
assert.deepEqual(pauseCalls.splice(0), [1, 0]);
context.settingsPaused = true;
context.menu.hidden = false;
// Closing settings must leave a pending Dynasty change paused. Otherwise
// the emulated game can advance while its backup is still being written.
run(shell.slice(find(/function\s+setMenu\s*\(/), find(/menuToggle\.addEventListener/)));
let busy = true, focusCount = 0;
element('lineup-back').click = () => { element('lineup').hidden = true; };
Object.assign(context, { dynastyCard: true, menuOpener: { focus() { ++focusCount; } },
  menuToggle: { setAttribute() {} } });
context.menu.getAttribute = name => name === 'aria-busy' && busy ? 'true' : null;
run('closeMenu()');
assert.equal(context.menu.hidden, false);
assert.equal(context.settingsPaused, true);
assert.equal(focusCount, 0);
assert.equal(element('lineup').hidden, false);
busy = false;
run('closeMenu()');
assert.equal(element('lineup').hidden, true);
assert.equal(context.menu.hidden, true);
assert.equal(context.settingsPaused, false);
assert.equal(focusCount, 1);
assert.deepEqual(pauseCalls.splice(0), [0]);
context.settingsPaused = true;
context.menu.hidden = false;
const priorCanvas=context.canvas;
let gameplayFocus=0;
context.canvas={focus(options){assert.equal(options.preventScroll,true);gameplayFocus++;}};
context.menuOpener=context.menuToggle;
assert.equal(context.Module.running,true);
busy=true;
run('closeMenu()');
assert.equal(gameplayFocus,0,'a pending backup keeps keyboard focus');
busy=false;
run('closeMenu()');
assert.equal(gameplayFocus,1,'Return to Dynasty hands keyboard input back to the game');
assert.deepEqual(pauseCalls.splice(0),[0]);
context.canvas=priorCanvas;
context.settingsPaused=true;
context.menu.hidden=false;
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
Object.assign(context, {settingsPaused:false, statsLog:false, last:50, lastGpu:0,
  lastEmuIdle:0, lastRenderIdle:0, lastVuIdle:0, lastInterpreted:0});
context.menu.hidden = true;
context.statsEl.hidden = true;
context.performance.now = () => 1050;
context.Module.onFrame(); // No heap or audio access for hidden stats.
assert.equal(context.Module.shortRenderWait,true,'active season playback rechecks the render queue');
assert.equal(context.statsEl.textContent, '');
context.statsEl.hidden = false;
Object.assign(context.Module, {HEAPU8:new Uint8Array(1), _ps2web_frames:()=>120, audioQueuedMs:()=>125});
context.frames = 59;
context.shown = 58;
context.performance.now = () => 2050;
context.Module.onFrame();
assert.match(context.statsEl.textContent, /^58\.0 refresh\/s · 60\.0 submitted\/s/);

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
