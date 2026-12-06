// Run against an isolated Chromium CDP profile and the local NCAA web server.
// Serve the matching widescreen checkpoints and cards for the selected pilot.
import assert from 'node:assert/strict';
import { measureCanvasPass, measureComputeDispatches, measureQueueCalls } from './probe_web_present_gpu.mjs';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { resolve } from 'node:path';

const [base, iso, directory, port = '9347', packArgument, ...selected] = process.argv.slice(2);
const receiverScenes = {
  'packaged-receivers': { state: 'receiver.state', card: 'receiver-card.ps2', stop: 60150 },
  'packaged-shoulders': { state: 'receiver-first.state', card: 'receiver-first-card.ps2', stop: 12480 },
};
const receiverTrials = Object.keys(receiverScenes).flatMap(name => [name, name + '-symbols']);
const unbranded = [...receiverTrials, 'playability', 'defensive-drive', 'packaged-drive', 'packaged-fourth-down', 'packaged-play-selection', 'iso-ui-menu-stock', 'iso-ui-menu-hd',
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
async function capturePcmDigest() {
  return read(`(async () => {
    const wav = FS.readFile('/probe-audio.wav');
    const view = new DataView(wav.buffer, wav.byteOffset, wav.byteLength);
    const bytes = view.getUint32(40, true);
    if (view.getUint32(0, true) !== 0x46464952 || view.getUint32(20, true) !== 0x00020001 ||
        view.getUint32(24, true) !== 48000 || view.getUint16(34, true) !== 16 ||
        !bytes || bytes % 4 || bytes + 44 !== wav.length) throw Error('Invalid SPU2 stereo PCM capture');
    const digest = await crypto.subtle.digest('SHA-256', new Uint8Array(wav));
    return { stereoFrames: bytes / 4, wavSha256: Array.from(new Uint8Array(digest),
      byte => byte.toString(16).padStart(2, '0')).join('') };
  })()`);
}
async function sendKey(code, hold = 120) {
  await call('Input.dispatchKeyEvent', { type: 'rawKeyDown', code, key: code === 'ArrowDown' ? code : code.slice(-1).toLowerCase() });
  await new Promise(done => setTimeout(done, hold));
  await call('Input.dispatchKeyEvent', { type: 'keyUp', code, key: code === 'ArrowDown' ? code : code.slice(-1).toLowerCase() });
}

async function trial(name, enabled, failure = '', navigate = false, brand = null) {
  logs = [];
  const mode = new URL(origin);
  const scenario = brand?.scenario;
  const decodeThreads = scenario?.playability && process.env.PLAYABILITY_DECODE_THREADS
    ? Number(process.env.PLAYABILITY_DECODE_THREADS) : undefined;
  if (decodeThreads !== undefined) assert.ok([64, 128, 256].includes(decodeThreads), 'Unsupported decode workgroup size');
  const traceCpu = name === 'packaged-drive' && process.env.PLAYABILITY_CPU_TRACE === '1';
  const traceDiscWaits = scenario?.playability && process.env.PLAYABILITY_TRACE_DISC_WAITS === '1';
  const fieldArt = process.env.PLAYABILITY_FIELD_ART !== '0';
  const state = scenario?.state ?? 'hd-verify.state';
  const card = scenario ? scenario.card : 'hd-verify.ps2';
  const stop = scenario?.stop ?? (navigate ? 2300 : 2270);
  mode.search = new URLSearchParams({ state, aspect: '16:9', PS2_SCALE: scenario?.scale ?? '2', pad: 'keys' });
  const outputHeight = scenario?.playability && process.env.PLAYABILITY_OUTPUT_HEIGHT === '480' ? '480' : '720';
  mode.searchParams.set('output', outputHeight);
  // The launcher uses these same presses to hold off live controller polling.
  for (const press of scenario?.presses ?? []) mode.searchParams.append('press', press);
  if (scenario?.playability) {
    if (traceDiscWaits) mode.searchParams.set('PS2_WEB_DISC_WAITS', '1');
    if (process.env.PLAYABILITY_PCM_DIGEST === '1') mode.searchParams.set('PS2_DUMP_AUDIO', '/probe-audio.wav');
    if (process.env.PLAYABILITY_VU0_INTERPRET === '1') mode.searchParams.set('PS2_VU0_INTERPRET', '1');
    if (!brand?.packaged || process.env.PLAYABILITY_LOOP_PROFILE === '1') {
      mode.searchParams.set('statslog', '');
      mode.searchParams.set('PS2_WEB_LOOP_PROFILE', '1');
    }
    if (decodeThreads !== undefined) mode.searchParams.set('PS2_DECODE_THREADS', String(decodeThreads));
    if (process.env.PLAYABILITY_TEXTURE_DECODE !== undefined) {
      assert.ok(['0', '1'].includes(process.env.PLAYABILITY_TEXTURE_DECODE));
      mode.searchParams.set('PS2_DECODE', process.env.PLAYABILITY_TEXTURE_DECODE);
    }
    if (process.env.PLAYABILITY_DECODE_COVERAGE) mode.searchParams.set('PS2_DECODE_MIN_COVERAGE', process.env.PLAYABILITY_DECODE_COVERAGE);
    if (process.env.PLAYABILITY_RASTER_TILE) mode.searchParams.set('PS2_RASTER_TILE', process.env.PLAYABILITY_RASTER_TILE);
  }
  if (brand?.interlace === 'current') mode.searchParams.set('PS2_NO_DEINTERLACE', '1');
  if (!card) mode.searchParams.set('nocard', '');
  await call('Page.navigate', { url: mode.href });
  await call('Page.bringToFront');
  await wait(`location.href === ${JSON.stringify(mode.href)} && document.readyState === 'complete' && typeof Module !== 'undefined' && Module.buildInfo?.isoBoot && !${exists('choose-disc')}?.disabled`);
  if (scenario?.presses?.length) {
    const end = Math.max(...scenario.presses.map(spec => {
      const [field, , duration = '6'] = spec.split(':');
      return Number(field) + Number(duration);
    }));
    assert.equal(await read('scriptedEnd'), end, 'live input must respect the last scripted release');
  }
  const { root } = await call('DOM.getDocument');
  const { nodeId } = await call('DOM.querySelector', { nodeId: root.nodeId, selector: '#disc-input' });
  assert.ok(nodeId);
  await call('DOM.setFileInputFiles', { nodeId, files: [resolve(iso)] });
  await wait(`!${exists('start')}?.disabled && !!Module.discFile`);
  if (scenario?.playability) {
    if (decodeThreads !== undefined) {
      await read(`{
        Module.probeDecodeThreads = {};
        const create = GPUDevice.prototype.createComputePipeline;
        GPUDevice.prototype.createComputePipeline = function(descriptor) {
          const pipeline = create.call(this, descriptor);
          const {entryPoint, constants} = descriptor.compute;
          if (entryPoint === 'decode' || entryPoint === 'match_replacement')
            Module.probeDecodeThreads[entryPoint] = constants?.DECODE_THREADS;
          return pipeline;
        };
      }`);
    }
    const discDelay = Number(process.env.PLAYABILITY_DISC_DELAY_MS ?? 0);
    assert.ok(Number.isSafeInteger(discDelay) && discDelay >= 0 && discDelay <= 1000);
    const traceDisc = traceDiscWaits || process.env.PLAYABILITY_TRACE_DISC === '1';
    if (discDelay || traceDisc) {
      await read(`{
        const readChunk = Module.readDiscChunk.bind(Module);
        Module.probeDiscReads = [];
        if (${traceDisc}) {
          const file = Module.discFile;
          const slice = file.slice.bind(file);
          Module.probeIsoSlices = [];
          file.slice = (...args) => {
            const blob = slice(...args);
            Module.probeIsoSlices.push([performance.now(), blob.size]);
            return blob;
          };
        }
        Module.readDiscChunk = async (...args) => {
          const start = performance.now(), field = Module.submittedField ?? 0;
          const bytes = await readChunk(...args);
          if (${discDelay}) await new Promise(resolve => setTimeout(resolve, ${discDelay}));
          if (${traceDisc}) Module.probeDiscReads.push([field, args[0], args[1], start, performance.now()]);
          return bytes;
        };
      }`);
    }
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
    if (${Boolean(brand?.packaged)}) fieldLogos.checked = ${fieldArt};
    if (${scenario?.symbols !== undefined}) {
      letteredPrompts.checked = ${!scenario?.symbols};
      letteredPrompts.dispatchEvent(new Event('change'));
    }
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
    if (${Boolean(scenario?.timing)}) {
      if (${process.env.PLAYABILITY_PRESENT_GPU === '1'}) {
        Module.finishPresentTiming = (${measureCanvasPass.toString()})(Module.canvas,
          () => Module.submittedField >= ${scenario?.timing ?? 0} && Module.submittedField < ${stop},
          ${stop - (scenario?.timing ?? stop)});
      }
      const queueProbe = ${process.env.PLAYABILITY_QUEUE_CALLS === '1'}
        ? (${measureQueueCalls.toString()})() : null;
      if (queueProbe) Module.probeQueueCalls = [];
      const computeProbe = ${process.env.PLAYABILITY_COMPUTE_DISPATCHES === '1'}
        ? (${measureComputeDispatches.toString()})() : null;
      const onFrame = Module.onFrame;
      Module.probeFrameTimes = [];
      Module.probeRefreshTimes = [];
      Module.probeAudioTimeline = [];
      let lastObservedField;
      const sampleRefresh = () => {
        const field = Module.submittedField;
        if (field >= ${scenario?.timing ?? 0} && field !== lastObservedField) {
          Module.probeRefreshTimes.push([field, performance.now()]);
          lastObservedField = field;
        }
        if (!(field >= ${stop})) requestAnimationFrame(sampleRefresh);
      };
      requestAnimationFrame(sampleRefresh);
      Module.onFrame = submittedField => {
        const field = Number.isSafeInteger(submittedField) ? submittedField : Module._ps2web_frames();
        if (field >= ${scenario?.timing ?? 0}) {
          if (computeProbe && !Module.probeComputeDispatches) {
            if (field >= ${stop}) Module.probeComputeDispatches = computeProbe.finish();
            else if (!Module.probeFrameTimes.length) computeProbe.start();
          }
          // Mark each distinct field so a slow window discovered after the run
          // can be selected in the CPU trace without replaying the game.
          if (${traceCpu} && field !== Module.probeLastMarkedField) {
            performance.mark('ncaa-field-' + field);
            Module.probeLastMarkedField = field;
          }
          Module.probeFrameTimes.push([field, performance.now()]);
          if (queueProbe && Module.probeQueueCalls.at(-1)?.[0] !== field) {
            Module.probeQueueCalls.push(queueProbe.snapshot(field));
            if (field >= ${stop}) queueProbe.restore();
          }
          if (audioDiagnostics.renderedFrames !== Module.probeLastAudio?.renderedFrames) {
            Module.probeFirstAudio ??= audioDiagnostics;
            Module.probeLastAudio = audioDiagnostics;
            Module.probeAudioTimeline.push([field, audioDiagnostics.renderedFrames, audioDiagnostics.missingPcmFrames]);
          }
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
  if (traceCpu) {
    // Browser-wide V8 sampling also reaches the busy synchronous Wasm workers.
    await call('Tracing.start', { categories: '-*,devtools.timeline,blink.user_timing,disabled-by-default-v8.cpu_profiler',
      transferMode: 'ReturnAsStream', streamCompression: 'gzip' });
  }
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
  if (traceCpu) {
    let onMessage;
    let timer;
    try {
      const streamReady = new Promise((done, reject) => {
        onMessage = event => {
          const message = JSON.parse(event.data);
          if (message.method === 'Tracing.tracingComplete') done(message.params.stream);
        };
        wire.addEventListener('message', onMessage);
        timer = setTimeout(() => reject(Error('Timed out flushing the gameplay CPU trace')), 35000);
      });
      const [stream] = await Promise.all([streamReady, call('Tracing.end')]);
      const blocks = [];
      try {
        for (;;) {
          const chunk = await call('IO.read', { handle: stream });
          blocks.push(Buffer.from(chunk.data, chunk.base64Encoded ? 'base64' : 'utf8'));
          if (chunk.eof) break;
        }
        await writeFile(resolve(directory, name + '-cpu.json.gz'), Buffer.concat(blocks));
      } finally {
        await call('IO.close', { handle: stream });
      }
    } finally {
      clearTimeout(timer);
      wire.removeEventListener('message', onMessage);
    }
  }
  const geometry = await read(`(() => {
    const {x,y,width,height} = canvas.getBoundingClientRect();
    return { x,y,width,height, framebuffer: [canvas.width,canvas.height], gpu: Module.gpuInfo,
             hd: Module.hdChalkboardPrepared, brand: Module.hdBrandPrepared, isoUi: Module.hdUiPrepared, frame: Module._ps2web_frames(),
             submittedField: Module.submittedField, wasmHeapBytes: Module.HEAPU8.byteLength,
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
  if (decodeThreads !== undefined) {
    geometry.decodeThreads = await read('Module.probeDecodeThreads');
    assert.equal(geometry.decodeThreads.decode, decodeThreads);
    if (brand?.packaged) assert.equal(geometry.decodeThreads.match_replacement, decodeThreads);
  }
  assert.equal(geometry.direct, true);
  if (smoothEdges !== undefined) assert.equal(geometry.smoothEdges, smoothEdges === '1');
  if (brand?.interlace) {
    assert.equal(geometry.videoEffectsAvailable, true);
    if (brand.interlace !== 'default') assert.equal(geometry.interlace, brand.interlace === 'adaptive' ? 'adaptive' : 'blend');
  }
  assert.equal(geometry.hd, enabled && failure !== 'source');
  assert.equal(logs.some(line => line.includes('[gpu] HD chalkboard ready')), enabled && failure !== 'source');
  const indexedMenu = brand?.packaged && await read("document.getElementById('bundled-logo-pack')?.content === 'indexed-menu'");
  const expectBrand = Boolean(brand?.enabled || (brand?.packaged && !indexedMenu));
  if (indexedMenu) {
    assert.equal(await read("performance.getEntriesByType('resource').some(r => r.name.endsWith('/branding.n11brand'))"), false);
    assert.equal(await read('Module.hdBrandLoadError'), false);
  }
  assert.equal(Boolean(geometry.brand), expectBrand);
  assert.equal(Boolean(geometry.isoUi), Boolean(brand?.isoUi));
  assert.equal(logs.some(line => line.includes('[gpu] NCAA branding pack ready')), expectBrand);
  assert.equal(logs.some(line => line.includes('[gpu] NCAA HD UI from ISO ready')), Boolean(brand?.isoUi));
  assert.equal(logs.some(line => line.includes('[gpu] NCAA menu textures ready')), Boolean(brand?.isoUi || (brand?.enabled && menuPack)));
  assert.equal(logs.some(line => line.includes('[gpu] NCAA play-call textures ready')), Boolean(brand?.isoUi || (brand?.enabled && playCallPack)));
  if (brand?.packaged) {
    geometry.packagedUi = await read(`(() => {
      const file = FS.open('/game/team-art.bin', 'r');
      const header = new Uint8Array(12);
      try { FS.read(file, header, 0, header.length, 0); } finally { FS.close(file); }
      return { groups: header[8], xbox: Module.hdLetteredPrepared, status: hdUiStatus.textContent };
    })()`);
    assert.equal(geometry.packagedUi.groups, 1 | (fieldArt ? 2 : 0) | (scenario?.symbols ? 0 : 4));
    assert.equal(Boolean(geometry.packagedUi.xbox), !scenario?.symbols);
    for (const label of ['menu lettering', 'team headings', 'scoreboard numbers', 'HD start menu applied.'])
      assert.ok(geometry.packagedUi.status.includes(label), geometry.packagedUi.status);
    assert.doesNotMatch(geometry.packagedUi.status, /Using upscaled ISO text/);
    assert.ok(logs.some(line => line.includes('[gpu] NCAA team artwork ready')));
    if (process.env.PLAYABILITY_EXPECT_VU0_AOT === '1') {
      for (const entry of ['01E8', '02F8'])
        assert.ok(logs.some(line => line.includes('[vu0-aot] entry ' + entry) && / calls [1-9]\d*$/.test(line)),
          'Compiled VU0 program did not execute at ' + entry);
    }
    if (process.env.PLAYABILITY_VU0_INTERPRET === '1')
      assert.ok(!logs.some(line => line.includes('[vu0-aot]')), 'Interpreter control dispatched a compiled VU0 program');
  }
  const { data } = await call('Page.captureScreenshot', {
    format: 'png', clip: { x: geometry.x, y: geometry.y, width: geometry.width, height: geometry.height, scale: 1 }
  });
  await writeFile(resolve(directory, name + '.png'), Buffer.from(data, 'base64'));
  const frameTimes = scenario?.timing ? await read('Module.probeFrameTimes') : undefined;
  const refreshTimes = scenario?.timing ? await read('Module.probeRefreshTimes') : undefined;
  const audio = scenario?.timing ? await read(`({first: Module.probeFirstAudio, last: Module.probeLastAudio,
    timeline: Module.probeAudioTimeline, state: typeof audio === 'object' ? audio?.state : null, bufferMs: Module.audioBufferMs})`) : undefined;
  const presentGpuMs = scenario?.timing && process.env.PLAYABILITY_PRESENT_GPU === '1'
    ? await read('Module.finishPresentTiming()') : undefined;
  if (scenario?.timing && process.env.PLAYABILITY_QUEUE_CALLS === '1')
    geometry.queueCalls = await read('Module.probeQueueCalls');
  if (scenario?.timing && process.env.PLAYABILITY_COMPUTE_DISPATCHES === '1') {
    geometry.computeDispatches = await read('Module.probeComputeDispatches');
    geometry.decodeCoverageSetting = await read('Module.ENV.PS2_DECODE_MIN_COVERAGE ?? null');
  }
  if (scenario?.playability && (traceDiscWaits || process.env.PLAYABILITY_TRACE_DISC === '1')) {
    geometry.discReads = await read('Module.probeDiscReads');
    geometry.isoSlices = await read('Module.probeIsoSlices');
  }
  if (traceDiscWaits) {
    const originMs = await read('performance.timeOrigin');
    geometry.discWaits = logs.filter(line => line.includes('[disc-wait]')).map(line => {
      const match = line.match(/\[disc-wait\] (\d+) ([\d.]+) ([\d.]+) (read|space)$/);
      assert.ok(match, 'Malformed worker ISO wait');
      return [Number(match[1]), Number(match[2]) - originMs, Number(match[3]) - originMs, match[4]];
    });
    assert.ok(geometry.discWaits.length, 'Expected ISO wait instrumentation during boot or replay');
  }
  if (mode.searchParams.has('PS2_DUMP_AUDIO')) geometry.spu2Pcm = await capturePcmDigest();
  return { ...geometry, loopProfile: mode.searchParams.has('PS2_WEB_LOOP_PROFILE'), iso: result.iso, logs, frameTimes, refreshTimes, audio, presentGpuMs };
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
  for (const name of ['defensive-drive', 'packaged-drive']) {
    if (!selected.includes(name)) continue;
    const packaged = name === 'packaged-drive';
    trials.push([name, packaged, '', false, { packaged, isoUi: packaged, interlace: packaged ? 'default' : 'blend', scenario: {
      state: 'motion-possession.state', card: 'motion-return-card.ps2', stop: 10740, timing: 9840, scale: '1',
      playability: true, presses: ['9827:cross:12', '9865:cross:12'],
    } }]);
  }
  for (const [name, scene] of Object.entries(receiverScenes)) {
    for (const symbols of [false, true]) {
      const key = symbols ? name + '-symbols' : name;
      if (selected.includes(key)) trials.push([key, true, '', false, {
        packaged: true, isoUi: true, scenario: { ...scene, scale: '1', symbols },
      }]);
    }
  }
  if (selected.includes('packaged-play-selection')) {
    trials.push(['packaged-play-selection', true, '', false, { packaged: true, isoUi: true, scenario: {
      state: 'motion-possession.state', card: 'motion-return-card.ps2', stop: 9808, scale: '1',
    } }]);
  }
  if (selected.includes('packaged-fourth-down')) {
    trials.push(['packaged-fourth-down', true, '', false, { packaged: true, isoUi: true, interlace: 'default', scenario: {
      state: 'fourth-down.state', card: 'fourth-down.ps2', stop: 17160, timing: 16260, scale: '1',
      playability: true, presses: ['16248:cross:12', '16330:cross:12', '16450:cross:12', '16530:cross:12'],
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
