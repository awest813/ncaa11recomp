// Run against an isolated Chromium CDP profile and the local NCAA web server.
// Serve the matching widescreen checkpoints and cards for the selected pilot.
import assert from 'node:assert/strict';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';

const [base, iso, directory, port = '9347', packArgument, ...selected] = process.argv.slice(2);
const unbranded = ['playability', 'defensive-drive', 'iso-ui-menu-stock', 'iso-ui-menu-hd',
  'iso-ui-scoreboard-stock', 'iso-ui-scoreboard-hd', 'iso-ui-drive-stock', 'iso-ui-drive-hd',
  'iso-ui-kickoff-stock', 'iso-ui-kickoff-hd'].includes(packArgument);
const brandPack = unbranded ? undefined : packArgument;
if (unbranded) selected.unshift(packArgument);
if (!base || !iso || !directory) throw Error('Usage: node scripts/probe_web_chalkboard.mjs URL ISO OUTPUT [CDP_PORT] [LOGO_PACK] [TRIAL ...]');
const packVersion = brandPack && (await readFile(brandPack)).subarray(0, 8).toString();
const menuPack = ['N11BRND2', 'N11BRND3'].includes(packVersion);
const playCallPack = packVersion === 'N11BRND3';
const libraryPack = packVersion === 'N11BRND4';
const origin = new URL(base);
if (!['127.0.0.1', 'localhost'].includes(origin.hostname)) throw Error('Use the local probe server');
await mkdir(directory, { recursive: true });
const targets = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json();
const page = targets.find(t => t.type === 'page');
if (!page) throw Error('No Chromium page');
const wire = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((ready, reject) => {
  wire.addEventListener('open', ready, { once: true });
  wire.addEventListener('error', reject, { once: true });
});
let serial = 0, logs = [];
const requests = new Map();
wire.onmessage = ({ data }) => {
  const message = JSON.parse(data);
  if (message.method === 'Runtime.consoleAPICalled') {
    logs.push(message.params.args.map(a => a.value ?? a.description).join(' '));
  }
  if (message.method === 'Runtime.exceptionThrown') logs.push(message.params.exceptionDetails.text);
  if (message.method === 'Network.loadingFailed') logs.push(`[network] ${message.params.errorText} ${message.params.blockedReason || ''}`);
  const complete = requests.get(message.id);
  if (complete) complete(message);
};
function call(method, params = {}) {
  return new Promise((ready, reject) => {
    const id = ++serial;
    const timer = setTimeout(() => { requests.delete(id); reject(Error('CDP timeout for ' + method)); }, 35000);
    requests.set(id, message => {
      clearTimeout(timer);
      requests.delete(id);
      if (message.error) reject(Error(JSON.stringify(message.error)));
      else ready(message.result);
    });
    wire.send(JSON.stringify({ method, id, params }));
  });
}
async function read(expression) {
  const result = await call('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, userGesture: true });
  if (result.exceptionDetails) throw Error(result.exceptionDetails.exception?.description || result.exceptionDetails.text);
  return result.result.value;
}
async function wait(expression, attempts = 180) {
  for (let i = 0; i < attempts; i++) {
    if (await read(expression)) return;
    await new Promise(done => setTimeout(done, 250));
  }
  throw Error('Wait timed out: ' + expression);
}
const exists = id => 'document.getElementById(' + JSON.stringify(id) + ')';
async function sendKey(code, hold = 120) {
  await call('Input.dispatchKeyEvent', { type: 'rawKeyDown', code, key: code === 'ArrowDown' ? code : code.slice(-1).toLowerCase() });
  await new Promise(done => setTimeout(done, hold));
  await call('Input.dispatchKeyEvent', { type: 'keyUp', code, key: code === 'ArrowDown' ? code : code.slice(-1).toLowerCase() });
}

async function trial(name, enabled, failure = '', navigate = false, brand = null) {
  logs = [];
  const mode = new URL(origin);
  const scenario = brand?.scenario;
  const state = scenario?.state ?? 'hd-verify.state';
  const card = scenario ? scenario.card : 'hd-verify.ps2';
  const stop = scenario?.stop ?? (navigate ? 2300 : 2270);
  mode.search = new URLSearchParams({ state, aspect: '16:9', PS2_SCALE: scenario?.scale ?? '2', pad: 'keys' });
  const outputHeight = scenario?.playability && process.env.PLAYABILITY_OUTPUT_HEIGHT === '480' ? '480' : '720';
  mode.searchParams.set('output', outputHeight);
  if (scenario?.playability) {
    mode.searchParams.set('statslog', '');
    mode.searchParams.set('PS2_WEB_LOOP_PROFILE', '1');
    if (process.env.PLAYABILITY_DECODE_THREADS) mode.searchParams.set('PS2_DECODE_THREADS', process.env.PLAYABILITY_DECODE_THREADS);
    if (process.env.PLAYABILITY_DECODE_COVERAGE) mode.searchParams.set('PS2_DECODE_MIN_COVERAGE', process.env.PLAYABILITY_DECODE_COVERAGE);
    if (process.env.PLAYABILITY_RASTER_TILE) mode.searchParams.set('PS2_RASTER_TILE', process.env.PLAYABILITY_RASTER_TILE);
  }
  if (brand?.interlace === 'current') mode.searchParams.set('PS2_NO_DEINTERLACE', '1');
  if (!card) mode.searchParams.set('nocard', '');
  await call('Page.navigate', { url: mode.href });
  await call('Page.bringToFront');
  await wait(`location.href === ${JSON.stringify(mode.href)} && document.readyState === 'complete' && typeof Module !== 'undefined' && Module.buildInfo?.isoBoot && !${exists('choose-disc')}?.disabled`);
  const { root } = await call('DOM.getDocument');
  const { nodeId } = await call('DOM.querySelector', { nodeId: root.nodeId, selector: '#disc-input' });
  assert.ok(nodeId);
  await call('DOM.setFileInputFiles', { nodeId, files: [resolve(iso)] });
  await wait(`!${exists('start')}?.disabled && !!Module.discFile`);
  if (scenario?.playability) {
    await read(`${exists('audio-buffer')}.value = ${JSON.stringify(process.env.PLAYABILITY_AUDIO_MS ?? '80')};
      ${exists('audio-buffer')}.dispatchEvent(new Event('change'));`);
  }
  if (brand?.interlace && brand.interlace !== 'default') {
    await read(`${exists('interlace')}.value = ${JSON.stringify(brand.interlace === 'adaptive' ? 'adaptive' : 'blend')};
      ${exists('interlace')}.dispatchEvent(new Event('change'));`);
  }
  const smoothEdges = process.env.PROBE_SMOOTH_EDGES;
  if (smoothEdges !== undefined) {
    assert.ok(['0', '1'].includes(smoothEdges), 'Expected PROBE_SMOOTH_EDGES to be 0 or 1');
    await read(`${exists('aa')}.checked = ${smoothEdges === '1'};
      ${exists('aa')}.dispatchEvent(new Event('change'));`);
  }
  if (brand?.enabled) {
    await read(`${exists('launch-settings')}.click()`);
    assert.ok(await read(`!${exists('menu')}.hidden && ${exists('hd-branding')}.getClientRects().length > 0`));
    const pack = await call('DOM.querySelector', { nodeId: root.nodeId, selector: '#hd-branding' });
    assert.ok(pack.nodeId);
    await call('DOM.setFileInputFiles', { nodeId: pack.nodeId, files: [resolve(brandPack)] });
    await wait(`${exists('hd-branding-status')}.textContent.includes('ready')`);
    await read(`${exists('settings-close')}.click()`);
  }
  const result = await read(`(async () => {
    const input = ${exists('hd-chalkboard')};
    if (input.parentElement.hidden) throw Error('HD launcher control is unavailable');
    input.checked = ${enabled};
    input.dispatchEvent(new Event('change'));
    const ui = ${exists('hd-ui')};
    if (${Boolean(brand?.isoUi)} && (!ui || ui.parentElement.hidden)) throw Error('ISO HD UI control is unavailable');
    if (ui) {
      ui.checked = ${Boolean(brand?.isoUi)};
      ui.dispatchEvent(new Event('change'));
    }
    if (${JSON.stringify(card ?? null)}) {
      const response = await fetch(${JSON.stringify('/' + card)}).catch(error => { throw Error('Card fetch: ' + error.message); });
      if (!response.ok) throw Error('Could not fetch test card');
      FS.writeFile('/memcard/Mcd001.ps2', new Uint8Array(await response.arrayBuffer()));
    }
    Module.arguments.push('--frames', ${JSON.stringify(String(stop))});
    for (const press of ${JSON.stringify(scenario?.presses ?? [])}) Module.arguments.push('--press', press);
    if (${Boolean(scenario?.timing)}) {
      const onFrame = Module.onFrame;
      Module.probeFrameTimes = [];
      Module.onFrame = submittedField => {
        const field = Number.isSafeInteger(submittedField) ? submittedField : Module._ps2web_frames();
        if (field >= ${scenario?.timing ?? 0}) {
          Module.probeFrameTimes.push([field, performance.now()]);
          if (!Module.probeFirstAudio) Module.probeFirstAudio = {...audioDiagnostics};
          Module.probeLastAudio = {...audioDiagnostics};
        }
        onFrame(submittedField);
      };
    }
    if (${JSON.stringify(failure)} === 'source') {
      const read = readDiscBytes;
      readDiscBytes = async (...args) => {
        const bytes = await read(...args);
        if (args[2] === chalkboardSource.offset) bytes[0] ^= 1;
        return bytes;
      };
    }
    if (${JSON.stringify(failure)} === 'runtime') {
      const prepare = prepareHdChalkboard;
      prepareHdChalkboard = async () => {
        await prepare();
        const path = '/game/chalkboard.rgba';
        const asset = FS.readFile(path);
        asset[0] ^= 1;
        FS.writeFile(path, asset);
      };
    }
    // Keep the presentation surface at 720 pixels when the test halt adds toolbar controls.
    document.getElementById('stage').style.flex = '0 0 720px';
    fitCanvas();
    return { iso: Module.discFile.name };
  })()`);
  await call('Input.dispatchMouseEvent', { type: 'mouseMoved', x: 0, y: 0 });
  if (process.env.PROBE_DISABLE_AUDIO === '1') await read('startAudio = async () => {}; true');
  await read(`${exists('start')}.click()`);
  if (navigate) {
    await wait('Module.hasFrame && Module.running');
    await sendKey('ArrowDown');
  }
  if (scenario?.gameplay) {
    await wait('Module.hasFrame && Module.running');
    await sendKey('KeyZ');
    await wait('Module._ps2web_frames() >= 8790');
    const down = { code: 'KeyG', key: 'g' }, up = { code: 'KeyT', key: 't' };
    await call('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...down });
    await new Promise(done => setTimeout(done, 260));
    await call('Input.dispatchKeyEvent', { type: 'rawKeyDown', ...up });
    await call('Input.dispatchKeyEvent', { type: 'keyUp', ...down });
    await new Promise(done => setTimeout(done, 140));
    await call('Input.dispatchKeyEvent', { type: 'keyUp', ...up });
  }
  await wait(`Module.hasFrame && !Module.running && Module._ps2web_frames() >= ${stop}`,
    scenario?.playability && scenario.scale === '2' ? 360 : 180);
  if (await read('Number.isSafeInteger(Module.submittedField)')) {
    await wait(`Module.submittedField === ${stop}`);
    await read('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))');
  }
  const geometry = await read(`(() => {
    const {x,y,width,height} = canvas.getBoundingClientRect();
    return { x,y,width,height, framebuffer: [canvas.width,canvas.height], gpu: Module.gpuInfo,
             hd: Module.hdChalkboardPrepared, brand: Module.hdBrandPrepared, isoUi: Module.hdUiPrepared, frame: Module._ps2web_frames(),
             submittedField: Module.submittedField,
             status: document.getElementById('status').textContent,
             widescreen: document.body.classList.contains('wide'), direct: !Module.presentCopy && !Module.noSurface,
             interlace: ${exists('interlace')}?.value, smoothEdges: ${exists('aa')}?.checked,
             videoEffectsAvailable: Module.videoEffectsAvailable };
  })()`);
  const expectedFramebuffer = outputHeight === '480' ? [854, 480]
    : scenario?.playability && process.env.PLAYABILITY_RETINA_BASELINE ? [2560, 1440] : [1280, 720];
  assert.deepEqual(geometry.framebuffer, expectedFramebuffer);
  assert.equal(geometry.width, 1280);
  assert.equal(geometry.height, 720);
  assert.equal(geometry.widescreen, true);
  assert.equal(geometry.direct, true);
  if (smoothEdges !== undefined) assert.equal(geometry.smoothEdges, smoothEdges === '1');
  if (brand?.interlace) {
    assert.equal(geometry.videoEffectsAvailable, true);
    if (brand.interlace !== 'default') assert.equal(geometry.interlace, brand.interlace === 'adaptive' ? 'adaptive' : 'blend');
  }
  assert.equal(geometry.hd, enabled && failure !== 'source');
  assert.equal(logs.some(line => line.includes('[gpu] HD chalkboard ready')), enabled && failure !== 'source');
  assert.equal(Boolean(geometry.brand), Boolean(brand?.enabled));
  assert.equal(Boolean(geometry.isoUi), Boolean(brand?.isoUi));
  assert.equal(logs.some(line => line.includes('[gpu] NCAA branding pack ready')), Boolean(brand?.enabled));
  assert.equal(logs.some(line => line.includes('[gpu] NCAA HD UI from ISO ready')), Boolean(brand?.isoUi));
  assert.equal(logs.some(line => line.includes('[gpu] NCAA menu textures ready')), Boolean(brand?.isoUi || (brand?.enabled && menuPack)));
  assert.equal(logs.some(line => line.includes('[gpu] NCAA play-call textures ready')), Boolean(brand?.isoUi || (brand?.enabled && playCallPack)));
  const { data } = await call('Page.captureScreenshot', {
    format: 'png', clip: { x: geometry.x, y: geometry.y, width: geometry.width, height: geometry.height, scale: 1 }
  });
  await writeFile(resolve(directory, name + '.png'), Buffer.from(data, 'base64'));
  const frameTimes = scenario?.timing ? await read('Module.probeFrameTimes') : undefined;
  const audio = scenario?.timing ? await read(`({first: Module.probeFirstAudio, last: Module.probeLastAudio,
    state: typeof audio === 'object' ? audio?.state : null, bufferMs: Module.audioBufferMs})`) : undefined;
  return { ...geometry, iso: result.iso, logs, frameTimes, audio };
}
const result = {};
const saveReport = () => writeFile(resolve(directory, 'browser-report.json'), JSON.stringify(result, null, 2) + '\n');
try {
  await call('Runtime.enable');
  await call('Network.enable');
  await call('Network.setCacheDisabled', { cacheDisabled: true });
  await call('Page.enable');
  await call('Emulation.setFocusEmulationEnabled', { enabled: true });
  const deviceScaleFactor = process.env.PLAYABILITY_RETINA ? 2 : 1;
  await call('Emulation.setDeviceMetricsOverride', { width: 1280, height: 790, deviceScaleFactor, mobile: false });
  const scenarios = {
    menus: { state: 'brand-modes.state', card: 'brand-modes-card.ps2', stop: 2270 },
    teams: { state: 'brand-teams.state', card: 'brand-team-card.ps2', stop: 4000 },
    conference: { state: 'brand-wide-title.state', stop: 82222 },
    gameplay: { state: 'brand-gameplay.state', card: 'brand-game-card.ps2', stop: 9200, gameplay: true },
  };
  const trials = brandPack ? Object.entries(scenarios).flatMap(([name, scenario]) =>
    [false, true].map(modern => [name + (modern ? '-modern' : '-stock'), false, '', false,
      { enabled: modern, scenario, isoUi: libraryPack }]))
      .concat(menuPack ? [['menus-combined', true, '', false, { enabled: true, scenario: scenarios.menus }]] : [])
    : [['warmup', false], ['stock', false], ['hd', true], ['fallback', true, 'source'],
       ['runtime-fallback', true, 'runtime'], ['navigation', true, '', true]];
  if (selected.length && brandPack) {
    const scoreboard = { state: 'motion-possession.state', card: 'motion-return-card.ps2', stop: 9808 };
    for (const enabled of [false, true]) {
      trials.push([enabled ? 'scoreboard-modern' : 'scoreboard-stock', false, '', false,
        { enabled, scenario: scoreboard, interlace: 'blend', isoUi: libraryPack }]);
    }
    if (libraryPack) {
      const nextTeam = { ...scenarios.teams, stop: 4030 };
      for (const enabled of [false, true]) {
        trials.push([enabled ? 'next-team-modern' : 'next-team-stock', false, '', true,
          { enabled, scenario: nextTeam, isoUi: true }]);
      }
    }
    for (const [name, scenario] of Object.entries({ menus: scenarios.menus,
      return: { state: 'motion-return.state', card: 'motion-return-card.ps2', stop: 9200 } })) {
      for (const interlace of ['blend', 'current', 'adaptive']) {
        trials.push([`${name}-${interlace}`, false, '', false, { enabled: true, scenario, interlace }]);
      }
    }
    for (const [name, scale, enabled] of [['return-1x', '1', false], ['return-2x', '2', false], ['return-2x-pack', '2', true]]) {
      const scenario = { state: 'motion-return.state', card: 'motion-return-card.ps2', stop: 9350, timing: 9230, scale };
      trials.push([name, false, '', false, { enabled, scenario, interlace: 'blend' }]);
    }
  }
  if (selected.includes('playability')) {
    trials.push(['playability', false, '', false, { enabled: false, interlace: 'blend', scenario: {
      state: 'motion-return.state', card: 'motion-return-card.ps2', stop: 9900, timing: 9210, scale: '1', playability: true,
    } }]);
  }
  if (selected.includes('defensive-drive')) {
    trials.push(['defensive-drive', false, '', false, { enabled: false, interlace: 'blend', scenario: {
      state: 'motion-possession.state', card: 'motion-return-card.ps2', stop: 10740, timing: 9840, scale: '1',
      playability: true, presses: ['9827:cross:12', '9865:cross:12'],
    } }]);
  }
  for (const [name, scenario] of Object.entries({ menu: scenarios.menus,
    scoreboard: { state: 'motion-possession.state', card: 'motion-return-card.ps2', stop: 9808 },
    kickoff: { state: 'motion-return.state', card: 'motion-return-card.ps2', stop: 9350, timing: 9230, playability: true },
    drive: { state: 'motion-possession.state', card: 'motion-return-card.ps2', stop: 10740, timing: 9840,
      playability: true, presses: ['9827:cross:12', '9865:cross:12'] } })) {
    for (const [mode, isoUi] of [['stock', false], ['hd', true]]) {
      const key = `iso-ui-${name}-${mode}`;
      if (selected.includes(key)) {
        const interlace = process.env.PROBE_INTERLACE ?? 'blend';
        assert.ok(['blend', 'adaptive', 'current', 'default'].includes(interlace), 'Unknown interlace mode');
        trials.push([key, false, '', false, { isoUi,
          scenario: { ...scenario, scale: ['2', '3'].includes(process.env.PROBE_ISO_UI_SCALE) ? process.env.PROBE_ISO_UI_SCALE : '1' }, interlace }]);
      }
    }
  }
  for (const name of selected) assert.ok(trials.some(trial => trial[0] === name), 'Unknown trial: ' + name);
  for (const [name, enabled, failure, navigate, brand] of trials) {
    if (selected.length && !selected.includes(name)) continue;
    try {
      result[name] = await trial(name, enabled, failure, navigate, brand);
      await saveReport();
      console.log(name, result[name].framebuffer, result[name].frame, result[name].gpu);
    } catch (error) {
      result[name] = { error: String(error), logs, status: await read('document.body.innerText.slice(-1800)').catch(() => '') };
      throw error;
    }
  }
} finally {
  await saveReport();
  await call('Page.navigate', { url: 'about:blank' }).catch(() => {});
  wire.close();
}
