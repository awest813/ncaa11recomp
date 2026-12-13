// Exercise the shipped input handlers against browser events and virtual pads.
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const built = process.argv.indexOf('--built-html');
const shell = fs.readFileSync(built < 0 ? new URL('../web/shell.html', import.meta.url) : process.argv[built+1], 'utf8');
const start = shell.indexOf('const keys = new Set();');
const end = shell.indexOf('const rtcConfig', start);
assert.ok(start >= 0 && end > start, 'browser input handlers are present');
const events = new Map(), pads = [], states = [], connections = [], pressures = [];
const motors = [0, 0];
let now = 0;
const listen = (type, fn) => events.set(type, fn);
const menu = { hidden: true };
const padStatus = { textContent: '' };
const padSelect = { addEventListener: listen, replaceChildren() {}, value: '' };
const overlay = { isConnected: false };
const launchHint = { hidden: true, textContent: '' };
const settingsHint = { hidden: true };
let starts = 0, startFocus = 0;
const launch = { disabled: true, click: () => starts++, focus: () => startFocus++ };
const elements = { pad: padSelect, 'pad-status': padStatus, overlay, start: launch, 'pad-launch-hint': launchHint,
  'pad-settings-help': settingsHint };
const document = { hidden: false, hasFocus: () => true, addEventListener: listen,
  getElementById: id => elements[id] };
const context = vm.createContext({
  document, window: { addEventListener: listen }, menu,
  navigator: { getGamepads: () => pads }, performance: { now: () => now },
  params: new URLSearchParams('press=60:cross:12,75:start&press=90:invalid:9'), localStorage: { getItem: () => null },
  testFrame: 1000,
  Event, Option: class {}, fingers: new Map(), touchPad: { buttons: 0, sticks: [null, null] },
  neutralTouch: () => ({ buttons: 0, sticks: [null, null] }),
  knobs: [{ style: {} }, { style: {} }],
  remotePlayer: null, guestRoom: null,
  Module: {
    _ps2web_pad: (...args) => states.push(args),
    _ps2web_pad_connected: (...args) => connections.push(args),
    _ps2web_pressure: (...args) => pressures.push(args),
    _ps2web_rumble: port => motors[port],
    _ps2web_frames: () => context.testFrame,
  },
});
vm.runInContext(shell.slice(start, end), context);
assert.match(padStatus.textContent, /Connect a gamepad and press any button/);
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
let sceneInputs=0;
context.Module.sceneInput=()=>{++sceneInputs;};
assert.equal(key('keydown', 'Enter', { closest: () => null }), true);
assert.equal(sceneInputs,1,'keyboard activity ends the temporary presentation lead');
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
sceneInputs=0;
pads[1].axes[0]=0.03;
poll();
assert.equal(sceneInputs,0,'normal stick drift leaves the transition queue alone');
pads[1].axes[0]=0.8;
poll();
assert.equal(sceneInputs,1,'local player two can end the transition queue with either stick');
context.Module.sceneInput=null;
pads[0].buttons[0] = { pressed: true, value: 0.5 };
pads[1].buttons[1] = { pressed: true, value: 1 };
pads[1].axes = [-1, 1, 0.5, -0.5];
events.get('gamepadconnected')();
assert.equal(state(0)[1], 1 << 14, 'first pad Cross maps to player one');
assert.deepEqual(state(1), [1, 1 << 13, 0, 255, 188, 67]);
assert.match(padStatus.textContent, /P1 .* Test pad 0\. Local P2 uses Test pad 1/);
pads[0].connected = false; events.get('gamepaddisconnected')();
assert.equal(state(0)[1], 0, 'automatic routing releases the disconnected first player');
assert.equal(state(1)[1], 1 << 13, 'the remaining player keeps port two in automatic mode');
assert.match(padStatus.textContent, /P1 uses keyboard and touch\. Local P2 uses Test pad 1/);
pads[0].connected = true; events.get('gamepadconnected')();
assert.equal(state(0)[1], 1 << 14, 'the returning pad fills the vacant first seat');
assert.equal(state(1)[1], 1 << 13);
const packed = pressures.findLast(p => p[0] === 0);
assert.equal((packed[4] >>> 16) & 255, 128, 'analog button pressure is preserved');
pads[0].buttons[7] = { pressed: true, value: 0.25 };
pads[0].buttons[2] = { pressed: true, value: 0.75 };
poll();
const livePressure = () => pressures.findLast(p => p[0] === 0);
assert.equal((livePressure()[3] >>> 8) & 255, 64, 'RT uses its own pressure byte');
assert.equal(livePressure()[4] >>> 24, 191, 'X uses the high pressure byte');
key('keydown', 'KeyA');
assert.equal(livePressure()[4] >>> 24, 255, 'keyboard X takes priority over analog X');
key('keyup', 'KeyA');
pads[0].buttons[2] = pads[0].buttons[7] = { pressed: false, value: 0 };
poll();
assert.equal(livePressure()[3], -1, 'released triggers reset to default pressure');
assert.equal(livePressure()[4] >>> 24, 255, 'released face buttons reset independently');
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
pads[0].axes = [0.07, 0.07, NaN, 0.13]; poll();
assert.deepEqual(state(0).slice(2), [128, 128, 128, 129], 'drift centers and valid travel begins smoothly beside the deadzone');
pads[0].axes = [1, -1]; poll();
assert.deepEqual(state(0).slice(2), [255, 0, 128, 128], 'a controller with only a left stick retains its full range');
run('touchPad.sticks[0] = { x: 0, y: 0 }'); poll();
assert.deepEqual(state(0).slice(2), [128, 128, 128, 128], 'a held centered touch stick takes precedence');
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
padSelect.value = '1'; events.get('change')();
assert.equal(state(0)[1], 1 << 13, 'explicit controller selection reorders players');
pads[1].connected = false; events.get('gamepaddisconnected')();
assert.equal(state(0)[1], 0, 'missing selected pad leaves player one neutral');
assert.equal(state(1)[1], 1 << 14, 'remaining pad stays on player two');
pads[1].connected = true; events.get('gamepadconnected')();
assert.equal(state(0)[1], 1 << 13, 'selected pad reclaims its seat when reconnected');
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
assert.deepEqual(state(1), [1, 1 << 14, 0, 255, 188, 67], 'one gamepad can supply player two');
key('keydown', 'KeyA');
assert.equal(state(0)[1], 1 << 15, 'keyboard player one remains independent of player two');
assert.equal(state(1)[1], 1 << 14);
pads.length = 0; events.get('gamepaddisconnected')();
assert.deepEqual(connections.at(-1), [1, 0], 'disconnecting the sole gamepad releases player two');
assert.equal(state(0)[1], 1 << 15, 'gamepad disconnect does not release a held keyboard control');
key('keyup', 'KeyA');
context.navigator.getGamepads = () => { throw new Error('Gamepad access denied'); };
key('keydown', 'KeyZ');
assert.equal(state(0)[1], 1 << 14, 'keyboard input survives a browser policy that denies gamepad access');
key('keyup', 'KeyZ');
console.log('Browser keyboard, two-pad mapping, pressure, focus, menu, script priority and disconnect checks passed');

// The WASM motor values are per PS2 port, but effects remain bound to their physical motors.
context.navigator.getGamepads = () => pads;
const effects = [];
const actuator = name => ({ effects: ['dual-rumble'],
  playEffect: (type, options) => { effects.push([name, type, options.weakMagnitude, options.strongMagnitude]); },
  reset: () => { effects.push([name, 'reset']); } });
pads.push({ ...pad(0), vibrationActuator: actuator('blue') }, { ...pad(1), vibrationActuator: actuator('gold') });
padSelect.value = '';
events.get('change')();
motors[0] = 1; motors[1] = 0xFF00;
poll();
assert.deepEqual(effects.splice(0), [['blue', 'dual-rumble', 1, 0], ['gold', 'dual-rumble', 0, 1]]);
now = 100; poll();
assert.deepEqual(effects, [], 'steady updates are rate limited');
now = 101; poll();
assert.equal(effects.splice(0).length, 2, 'sustained vibration refreshes before it expires');
padSelect.value = '1'; events.get('change')();
assert.deepEqual(effects.splice(0), [['gold', 'dual-rumble', 1, 0], ['blue', 'dual-rumble', 0, 1]], 'swap updates physical motors without resetting newly started effects');
motors[0] = 0; poll();
assert.deepEqual(effects.splice(0), [['gold', 'reset']], 'clearing rumble stops only the correct pad');
pads[0].connected = false; events.get('gamepaddisconnected')();
assert.deepEqual(effects.splice(0), [['blue', 'reset']], 'a disconnected pad stops its last effect');
pads[0].connected = true; events.get('gamepadconnected')();
assert.deepEqual(effects.splice(0), [['blue', 'dual-rumble', 0, 1]], 'reconnect applies the active port immediately');
run('remotePlayer = "guest"; var remoteSeen = 101'); poll();
assert.deepEqual(effects.splice(0), [['blue', 'reset']], 'a remote player taking P2 stops the local P2 pad');
run('remotePlayer = null'); poll();
assert.equal(effects.splice(0).length, 1);
events.get('blur')(); poll();
assert.deepEqual(effects.splice(0), [['blue', 'reset']], 'blur immediately stops and suppresses vibration');
events.get('focus')(); poll();
assert.equal(effects.splice(0).length, 1);
menu.hidden = false; run('releaseInput()'); poll();
assert.deepEqual(effects.splice(0), [['blue', 'reset']], 'settings suppress vibration while open');
menu.hidden = true; poll();
assert.equal(effects.splice(0).length, 1);
events.get('pagehide')(); poll();
assert.deepEqual(effects.splice(0), [['blue', 'reset']], 'pagehide immediately stops vibration');
events.get('pageshow')(); poll();
assert.equal(effects.splice(0).length, 1);
run('inputReady = false; releaseInput()');
assert.deepEqual(effects.splice(0), [['blue', 'reset']], 'runtime halt can stop a motor after input shuts down');
run('inputReady = true');
pads[0].vibrationActuator = { effects: ['trigger-rumble'], playEffect: () => effects.push('unexpected') };
poll();
assert.deepEqual(effects, [], 'skips actuators that only advertise trigger effects');
pads[0].vibrationActuator = { playEffect: () => { throw new Error('disabled'); }, reset: () => Promise.reject(new Error('hidden')) };
assert.doesNotThrow(poll, 'a synchronous actuator error leaves polling available');
assert.doesNotThrow(() => events.get('blur')(), 'rejected motor stops leave the release path available');
console.log('Gamepad rumble routing, refresh, disconnection, focus and actuator errors passed');

// Start belongs to the launcher until the game starts and the launching pad releases it.
pads.splice(0, pads.length, pad(0), pad(1));
motors.fill(0);
context.navigator.userActivation = { hasBeenActive: false };
events.get('focus')();
run("inputReady = false; padChoice = '1'");
overlay.isConnected = true;
const publish = () => run('publishInput()');
const startButton = (port, down) => { pads[port].buttons[9] = { pressed: down, value: Number(down) }; publish(); };
publish();
startButton(1, true);
assert.equal(starts, 0, 'no launch until the disc is ready');
assert.equal(launchHint.hidden, false);
assert.match(launchHint.textContent, /both sticks to open settings/i);
launch.disabled = false;
publish();
assert.equal(startFocus, 0, 'a press held during disc selection cannot start after it becomes ready');
assert.match(launchHint.textContent, /Click Play or press Enter/);
startButton(1, false); startButton(1, true);
assert.equal(startFocus, 1, 'a pad can focus the real button when the browser is waiting on an audio gesture');
assert.equal(starts, 0);
context.navigator.userActivation.hasBeenActive = true;
startButton(1, false);
startButton(0, true);
assert.equal(starts, 0, 'the selected pad owns the launcher');
startButton(0, false);
menu.hidden = false;
startButton(1, true);
menu.hidden = true;
publish();
assert.equal(starts, 0, 'Start held in Settings cannot launch when Settings closes');
startButton(1, false); startButton(1, true);
assert.equal(starts, 1);
assert.match(launchHint.textContent, /Press Start/);
overlay.isConnected = false;
run('inputReady = true');
publish();
assert.equal(state(0)[1], 0, 'the launch press stays out of the first in-game packet');
startButton(1, false); startButton(1, true);
assert.equal(state(0)[1], 1 << 3, 'the next Start press reaches the game');
console.log('Controller launch, audio gesture, settings, and first in-game packet checks passed');

// The web overlay takes the chord and navigation buttons before writing a game packet.
run("padChoice = ''");
startButton(1, false);
let outputChanges = 0;
const settingsOrder = ['settings-close', 'output-height', 'open-menu-font', 'lettered-prompts', 'aa', 'interlace', 'pad', 'controls-toggle'];
menu.querySelectorAll = () => settingsOrder.map(id => elements[id]);
for (const id of settingsOrder) {
  const control = elements[id] ??= {};
  Object.assign(control, { id, focus: () => { document.activeElement = control; },
    matches: () => !!control.disabled, getClientRects: () => [1] });
}
elements['output-height'].tagName = 'SELECT';
elements['output-height'].selectedIndex = 0;
elements['output-height'].options = [{}, {}];
elements['output-height'].dispatchEvent = () => outputChanges++;
context.setMenu = open => { menu.hidden = !open; run('releaseInput()'); };
context.closeMenu = () => { menu.hidden = true; };
context.canvas = {};
const overlayButtons = (...down) => {
  const buttons = pads[0].buttons;
  for (let i = 0; i < buttons.length; i++) buttons[i] = { pressed: down.includes(i), value: Number(down.includes(i)) };
  publish();
};
overlayButtons();
overlayButtons(10);
assert.equal(state(0)[1], 1 << 1, 'a single stick button reaches the game');
overlayButtons();
overlayButtons(10, 11);
assert.equal(menu.hidden, false);
assert.equal(state(0)[1], 0, 'opening Settings consumes the chord');
assert.equal(document.activeElement.id, 'output-height');
overlayButtons(15);
assert.equal(elements['output-height'].selectedIndex, 1);
assert.equal(outputChanges, 1, 'right changes the live output setting once');
overlayButtons(15);
assert.equal(outputChanges, 1, 'holding right cannot repeat the change');
{
  const choices = [];
  const page = {id:'bowl-page', tagName:'SELECT', matches:()=>false, getClientRects:()=>[1],
    options:[{}, {hidden:true}, {disabled:true}, {parentElement:{tagName:'OPTGROUP', disabled:true}}, {}],
    selectedIndex:0, dispatchEvent(event){assert.equal(event.type,'change');choices.push(this.selectedIndex);}};
  const school = {...page, id:'postseason-school', options:Array.from({length:7},()=>({}))};
  const saved = menu.querySelectorAll;
  menu.querySelectorAll = () => [page, school];
  document.activeElement = page;
  overlayButtons();overlayButtons(15);overlayButtons(14);overlayButtons(15,14);
  assert.deepEqual(choices,[4,0],'skip unavailable postseason pages both ways');
  document.activeElement = school;
  overlayButtons();overlayButtons(15);
  now+=399;overlayButtons(15);
  assert.equal(school.selectedIndex,1,'tap changes only one school');
  now++;overlayButtons(15);
  assert.equal(school.selectedIndex,2);
  now+=1800;overlayButtons(15);overlayButtons(15);
  assert.equal(school.selectedIndex,3,'no burst of changes after a stall');
  now+=65;overlayButtons(15);
  assert.equal(school.selectedIndex,4);
  document.activeElement = page;
  now+=500;overlayButtons(15);
  document.activeElement = school;
  now+=500;overlayButtons(15);
  assert.equal(school.selectedIndex,4,'moving focus cancels a held direction');
  overlayButtons(14);now+=400;overlayButtons(14);
  assert.equal(school.selectedIndex,2);
  document.hidden=true;overlayButtons(14);document.hidden=false;
  now+=800;overlayButtons(14);
  assert.equal(school.selectedIndex,2,'returning to the tab requires another press');
  overlayButtons();overlayButtons(14);overlayButtons();
  now+=800;overlayButtons();
  assert.equal(school.selectedIndex,1,'release stops repeat');
  menu.querySelectorAll=saved;
  elements['output-height'].focus();
}
overlayButtons(13);
assert.equal(document.activeElement.id, 'open-menu-font');
let fontChanges = 0;
elements['open-menu-font'].click = () => fontChanges++;
overlayButtons(0);
overlayButtons(0);
assert.equal(fontChanges, 1, 'A toggles the focused font setting once per press');
elements['lettered-prompts'].disabled = true;
overlayButtons(13);
assert.equal(document.activeElement.id, 'aa', 'D-pad down moves through visible controls');
elements['dynasty-bracket'] = {hidden:true};
elements['dynasty-records'] = {hidden:false};
elements['records-back'] = {click() { elements['dynasty-records'].hidden = true; }};
overlayButtons(1);
assert.equal(elements['dynasty-records'].hidden,true,'B leaves standings before settings');
assert.equal(menu.hidden,false,'standing controls keep the player paused');
overlayButtons();
elements['dynasty-bracket'] = {hidden:false};
elements['bracket-back'] = {click() { elements['dynasty-bracket'].hidden = true; }};
overlayButtons(1);
assert.equal(elements['dynasty-bracket'].hidden,true,'B leaves the bracket first');
assert.equal(menu.hidden,false,'returning to settings keeps the game paused');
overlayButtons();
elements.lineup = {hidden:false};
elements['lineup-results'] = {hidden:false,click() { this.hidden=true; }};
elements['lineup-back'] = {click() { elements.lineup.hidden=true; }};
const controlsBeforeRoster = menu.querySelectorAll;
const schoolLink = {matches:()=>false,getClientRects:()=>[1],focus(){document.activeElement=this;},
  click(){elements['lineup-results'].hidden=false;}};
menu.querySelectorAll = selector => selector.includes('#lineup-list button') ? [schoolLink] : [];
overlayButtons(13);
assert.equal(document.activeElement,schoolLink);
elements['lineup-results'].hidden=true;
overlayButtons(0);
assert.equal(elements['lineup-results'].hidden,false);
overlayButtons(1);
assert.equal(elements['lineup-results'].hidden,true,'B first returns to the national search');
assert.equal(elements.lineup.hidden,false);
overlayButtons();
overlayButtons(1);
assert.equal(elements.lineup.hidden,true,'B then returns to settings');
assert.equal(menu.hidden,false);
menu.querySelectorAll = controlsBeforeRoster;
overlayButtons();
overlayButtons(1, 13);
assert.equal(menu.hidden, true);
assert.equal(state(0)[1], 0, 'B closes the overlay without sending Circle or the held D-pad to the game');
overlayButtons(1, 13);
assert.equal(state(0)[1], 0, 'overlay buttons remain consumed until release');
overlayButtons();
overlayButtons(1);
assert.equal(state(0)[1], 1 << 13, 'a new Circle press returns to the game');
overlayButtons();
overlay.isConnected = true;
run('inputReady = false');
overlayButtons(10, 11);
assert.equal(menu.hidden, false, 'the settings chord also works before the game starts');
overlayButtons(13);
assert.equal(document.activeElement.id, 'open-menu-font');
overlayButtons(0);
assert.equal(fontChanges, 2, 'HD preferences are editable from a pad before boot');
overlayButtons(1);
assert.equal(menu.hidden, true);
console.log('Controller settings chord, 720p/480p selection and gameplay input isolation passed');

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
const touchSource = shell.slice(shell.indexOf('const touchRoot ='), shell.indexOf('const hdChalkboard ='));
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
