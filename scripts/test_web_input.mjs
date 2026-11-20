// Exercise the shipped input handlers against browser events and virtual pads.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const shell = fs.readFileSync(new URL('../web/shell.html', import.meta.url), 'utf8');
const start = shell.indexOf('const keys = new Set();');
const end = shell.indexOf('const rtcConfig', start);
assert.ok(start >= 0 && end > start, 'browser input handlers are present');
const events = new Map(), pads = [], states = [], connections = [], pressures = [];
const listen = (type, fn) => events.set(type, fn);
const menu = { hidden: true };
const document = { hidden: false, hasFocus: () => true, addEventListener: listen,
  getElementById: () => ({ addEventListener() {}, replaceChildren() {} }) };
const context = vm.createContext({
  document, window: { addEventListener: listen }, menu,
  navigator: { getGamepads: () => pads }, performance: { now: () => 0 },
  params: new URLSearchParams('press=60:cross:12,75:start&press=90:invalid:9'), localStorage: { getItem: () => null },
  testFrame: 1000,
  Option: class {}, fingers: new Map(), touchPad: { buttons: 0, sticks: [null, null] },
  neutralTouch: () => ({ buttons: 0, sticks: [null, null] }),
  knobs: [{ style: {} }, { style: {} }],
  remotePlayer: null, guestRoom: null,
  Module: {
    _ps2web_pad: (...args) => states.push(args),
    _ps2web_pad_connected: (...args) => connections.push(args),
    _ps2web_pressure: (...args) => pressures.push(args),
    _ps2web_rumble: () => 0,
    _ps2web_frames: () => context.testFrame,
  },
});
vm.runInContext(shell.slice(start, end), context);
const run = code => vm.runInContext(code, context);
const poll = () => run('pollInput()');
const key = (type, code, target) => {
  let prevented = false;
  events.get(type)({ code, target, preventDefault() { prevented = true; } });
  return prevented;
};
const state = port => states.findLast(s => s[0] === port);
const pad = index => ({ index, id: `Test pad ${index}`, axes: [0, 0, 0, 0],
  buttons: Array.from({ length: 16 }, () => ({ pressed: false, value: 0 })) });

assert.equal(key('keydown', 'Enter'), false, 'Play keeps native keyboard activation before the backend is ready');
key('keyup', 'Enter');
key('keydown', 'KeyZ'); key('keyup', 'KeyZ');
assert.equal(states.length, 0, 'input waits until the backend is ready');
run('inputReady = true');
const toolbarButton = { closest: selector => selector.split(',').some(part => part.trim() === 'button') ? toolbarButton : null };
assert.equal(key('keydown', 'Enter', toolbarButton), false, 'toolbar buttons keep keyboard activation during play');
assert.equal(states.length, 0, 'toolbar activation must not send Start to the game');
assert.equal(key('keydown', 'Enter', { closest: () => null }), true);
assert.equal(state(0)[1], 1 << 3, 'Enter on the game still sends Start');
key('keyup', 'Enter');
key('keydown', 'KeyZ');
assert.equal(state(0)?.[1], 1 << 14, 'press publishes without waiting for a rendered frame');
key('keyup', 'KeyZ');
assert.equal(state(0)[1], 0, 'release publishes without waiting for a rendered frame');
poll();
assert.deepEqual(state(0), [0, 0, 128, 128, 128, 128]);
key('keydown', 'KeyZ'); key('keydown', 'KeyI'); poll();
assert.deepEqual(state(0), [0, 1 << 14, 128, 0, 128, 128]);
events.get('blur')();
assert.deepEqual(state(0), [0, 0, 128, 128, 128, 128], 'blur releases held controls immediately');
key('keydown', 'KeyZ'); poll();
assert.equal(state(0)[1], 0, 'unfocused key presses are ignored');
events.get('focus')();
key('keydown', 'KeyG'); key('keydown', 'KeyR'); key('keydown', 'Digit3'); key('keydown', 'Digit4'); poll();
assert.deepEqual(state(0), [0, (1 << 1) | (1 << 2), 128, 128, 0, 255], 'keyboard reaches right stick and both stick clicks');
key('keyup', 'KeyG'); key('keyup', 'KeyR'); key('keyup', 'Digit3'); key('keyup', 'Digit4');
key('keydown', 'Numpad8'); key('keydown', 'Numpad6'); poll();
assert.deepEqual(state(0), [0, 0, 128, 128, 255, 0], 'numpad reaches right-stick upswing');
events.get('blur')();
assert.deepEqual(state(0), [0, 0, 128, 128, 128, 128], 'blur centers both sticks');
events.get('focus')();
pads.push(pad(0), pad(1));
pads[0].buttons[0] = { pressed: true, value: 0.5 };
pads[1].buttons[1] = { pressed: true, value: 1 };
pads[1].axes = [-1, 1, 0.5, -0.5];
poll();
assert.equal(state(0)[1], 1 << 14, 'first pad Cross maps to player one');
assert.deepEqual(state(1), [1, 1 << 13, 0, 255, 191, 64]);
const packed = pressures.findLast(p => p[0] === 0);
assert.equal((packed[4] >>> 16) & 255, 128, 'analog button pressure is preserved');
const beforeRefresh = states.length;
poll();
assert.ok(states.length > beforeRefresh, 'physical controls refresh after a backend reset or state load');
const animation = [];
context.requestAnimationFrame = callback => animation.push(callback);
vm.runInContext(shell.slice(shell.indexOf('let shown = 0, fresh = false;'), shell.indexOf('var Module = {')), context);
pads[0].axes[0] = 1;
animation.shift()();
assert.equal(state(0)[2], 255, 'animation loop samples gamepads without a rendered frame callback');
assert.equal(animation.length, 1, 'input sampling schedules the next animation frame');
pads[0].axes[0] = 0;
pads[0].axes[2] = -0.5;
key('keydown', 'KeyY'); poll();
assert.equal(state(0)[4], 255, 'keyboard right stick takes precedence over a connected pad');
key('keyup', 'KeyY');
run('touchPad = { buttons: 0, sticks: [{ x: -1, y: 1 }, { x: 1, y: -1 }] }'); poll();
assert.deepEqual(state(0), [0, 1 << 14, 0, 255, 255, 0], 'both touch sticks reach the same player');
events.get('blur')();
assert.deepEqual(state(0), [0, 0, 128, 128, 128, 128], 'blur releases both touch sticks');
events.get('focus')(); poll();
menu.hidden = false; run('releaseInput()');
assert.equal(state(0)[1], 0); assert.equal(state(1)[1], 0, 'menu neutralizes both pads');
menu.hidden = true; poll();
document.hidden = true; events.get('visibilitychange')();
assert.equal(state(0)[1], 0); assert.equal(state(1)[1], 0, 'hidden page releases both pads');
document.hidden = false; events.get('visibilitychange')();
run("padChoice = '1'"); poll();
assert.equal(state(0)[1], 1 << 13, 'explicit controller selection reorders players');
pads.pop(); poll();
assert.equal(state(0)[1], 0, 'missing selected pad leaves player one neutral');
assert.equal(state(1)[1], 1 << 14, 'remaining pad stays on player two');
pads.push(pad(1));
pads[1].buttons[1] = { pressed: true, value: 1 };
poll(); assert.equal(state(0)[1], 1 << 13, 'selected pad reclaims its seat when reconnected');
for (const frame of [0, 65, 74, 81]) {
  context.testFrame = frame;
  states.length = 0; poll();
  assert.equal(states.filter(s => s[0] === 0).length, 0, 'live input cannot overwrite a URL script, its gaps or final release');
  assert.ok(states.some(s => s[0] === 1), 'player two remains live during player one startup scripts');
}
key('keydown', 'KeyS');
context.testFrame = 82;
poll();
assert.ok(states.some(s => s[0] === 0), 'live input refresh resumes immediately after the last valid scripted press');
assert.ok(state(0)[1] & (1 << 12), 'physical controls held during the script take over afterward');
key('keyup', 'KeyS');
pads.splice(1);
pads[0].axes = [-1, 1, 0.5, -0.5];
run("padChoice = 'keys'"); poll();
assert.deepEqual(state(0), [0, 0, 128, 128, 128, 128], 'keyboard-only player one does not inherit the first gamepad');
assert.deepEqual(state(1), [1, 1 << 14, 0, 255, 191, 64], 'one gamepad can supply player two');
key('keydown', 'KeyA');
assert.equal(state(0)[1], 1 << 15, 'keyboard player one remains independent of player two');
assert.equal(state(1)[1], 1 << 14);
pads.length = 0; poll();
assert.deepEqual(connections.at(-1), [1, 0], 'disconnecting the sole gamepad releases player two');
assert.equal(state(0)[1], 1 << 15, 'gamepad disconnect does not release a held keyboard control');
key('keyup', 'KeyA');
console.log('Browser keyboard, two-pad mapping, pressure, focus, menu, script priority and disconnect checks passed');

// Feed actual multitouch events to the embedded handler, including one finger
// crossing to the other stick and releasing only one of two held sticks.
const knobElements = [{ style: {} }, { style: {} }];
const region = (left, stick) => ({ dataset: { stick },
  hasAttribute: name => name === 'data-stick', closest: () => regions[stick],
  getBoundingClientRect: () => ({ left, top: 0, width: 100, height: 100 }) });
const regions = { left: region(0, 'left'), right: region(200, 'right') };
const button = { dataset: { btn: String(1 << 14) }, closest: selector => selector === '[data-btn]' ? button : null };
const root = { addEventListener() {}, contains: el => el === button, querySelectorAll: () => [] };
const touchContext = vm.createContext({
  publishInput: () => { touchPublishes++; },
  params: new URLSearchParams(), matchMedia: () => ({ matches: false }),
  document: {
    getElementById: id => id === 'touch' ? root : knobElements[id === 'knob' ? 0 : 1],
    elementFromPoint: x => x >= 400 ? button : x >= 200 ? regions.right : regions.left,
    body: { classList: { add() {} } },
  },
});
let touchPublishes = 0;
const touchSource = shell.slice(shell.indexOf('const touchRoot ='), shell.indexOf('const scaleSelect ='));
assert.ok(touchSource.includes('function onTouch'));
vm.runInContext(touchSource, touchContext);
const touch = (identifier, clientX, clientY) => ({ identifier, clientX, clientY });
const feed = touches => touchContext.onTouch({ touches, preventDefault() {} });
const touchState = () => JSON.parse(vm.runInContext('JSON.stringify(touchPad)', touchContext));
feed([touch(1, 100, 50), touch(2, 250, 100), touch(3, 450, 50)]);
assert.deepEqual(touchState(), { buttons: 1 << 14, sticks: [{ x: 1, y: 0 }, { x: 0, y: 1 }] });
feed([touch(2, 250, 0)]);
assert.deepEqual(touchState(), { buttons: 0, sticks: [null, { x: 0, y: -1 }] }, 'release leaves the other stick active');
assert.equal(knobElements[0].style.transform, '');
feed([touch(2, 150, 50)]);
assert.deepEqual(touchState().sticks, [null, { x: -1, y: 0 }], 'finger remains assigned to its starting stick');
feed([]);
assert.deepEqual(touchState(), { buttons: 0, sticks: [null, null] });
assert.equal(knobElements[1].style.transform, '');
assert.equal(vm.runInContext('fingers.size', touchContext), 0);
assert.equal(touchPublishes, 4, 'every touch change publishes immediately');
console.log('Simultaneous touch sticks, buttons, upswing, finger ownership and release checks passed');
