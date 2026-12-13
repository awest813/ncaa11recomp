// Run against an isolated Chromium CDP profile and the local NCAA web server.
// Serve the matching widescreen checkpoints and cards for the selected pilot.
import assert from 'node:assert/strict';
import { measureCanvasPass, measureComputeDispatches, measureQueueCalls } from './probe_web_present_gpu.mjs';
import { mkdir, readFile, writeFile } from 'node:fs/promises';
import { gzipSync } from 'node:zlib';
import { resolve } from 'node:path';

const [base, iso, directory, port = '9347', packArgument, ...selected] = process.argv.slice(2);
// A supervising process can retain captures until the temporary browser
// profile has closed. Keep the usual file layout for ordinary probes.
const streamCapture = process.env.PLAYABILITY_CAPTURE_STDOUT === '1';
async function captureFile(file, bytes) {
  if (!streamCapture) return writeFile(resolve(directory,file),bytes);
  const line='CAPTURE '+file+' '+bytes.toString('base64')+'\n';
  await new Promise((resolve,reject)=>process.stdout.write(line,error=>error?reject(error):resolve()));
}
const receiverScenes = {
  'packaged-receivers': { state: 'receiver.state', card: 'receiver-card.ps2', stop: 60150 },
  'packaged-shoulders': { state: 'receiver-first.state', card: 'receiver-first-card.ps2', stop: 12480 },
};
const receiverTrials = Object.keys(receiverScenes).flatMap(name => [name, name + '-symbols']);
const campusScenes = {
  'season-usc': ['usfaway', 7800],
  'season-dogs': ['dogs', 8000], 'season-tech-road': ['dogs', 8450],
  'season-ucf': ['ucf', 8110], 'season-ucf-road': ['rebels', 8340],
  'season-rebels': ['rebels', 8020], 'season-powder': ['rebels', 8020],
  'season-red': ['rebels', 8020], 'season-rebels-white': ['miami', 7200],
  'season-georgia': ['tech', 8380], 'season-tech': ['tech', 8020], 'season-tech-gold': ['tech', 8020],
  'season-tcu': ['frogs', 7810], 'season-tcu-black': ['frogs', 7810],
  'season-tcu-road': ['knights', 8910],
  'season-ucla-stadium': ['knights', 8400], 'season-ucla': ['knights', 10620],
  'season-miami-road': ['miamiroad', 8960],
  'season-psu-home': ['psuhome', 7360], 'season-psu-alt': ['psuhome', 7360],
  'season-psu-road': ['psuroad', 6990],
  'season-fsu-home': ['fsuhome', 7060],
  'season-usf-home': ['usfhome', 8250], 'season-usf-road': ['usfroad', 7900],
  'season-miami': ['miami', 6800], 'season-ole-miss': ['miami', 7200],
  'season-clemson': ['acc', 8800], 'season-fsu': ['acc', 9000],
  'season-harvard': ['fcs', 8200], 'season-famu': ['fcs', 8400],
  'season-menu': ['menu', 5210, Array.from({ length: 73 }, (_, i) => (4048 + 16*i) + ':up:6')],
};
const unbranded = [...receiverTrials, ...Object.keys(campusScenes), 'season-reset', 'season-offense', 'season-minute', 'season-transition', 'season-extended', 'season-three-minute', 'playability', 'defensive-drive', 'stock-drive', 'logos-drive', 'season-drive', 'season-lsu-white', 'packaged-drive', 'packaged-fourth-down', 'packaged-play-selection', 'iso-ui-menu-stock', 'iso-ui-menu-hd',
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
async function capturePcmDigest(includePcm) {
  return read(`(async () => {
    const wav = FS.readFile('/probe-audio.wav');
    const view = new DataView(wav.buffer, wav.byteOffset, wav.byteLength);
    const bytes = view.getUint32(40, true);
    if (view.getUint32(0, true) !== 0x46464952 || view.getUint32(20, true) !== 0x00020001 ||
        view.getUint32(24, true) !== 48000 || view.getUint16(34, true) !== 16 ||
        !bytes || bytes % 4 || bytes + 44 !== wav.length) throw Error('Invalid SPU2 stereo PCM capture');
    const sha = async data => Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', data)),
      byte => byte.toString(16).padStart(2, '0')).join('');
    const result = { stereoFrames: bytes / 4, wavSha256: await sha(wav) };
    if (${Boolean(includePcm)}) result.pcmSha256 = await sha(wav.subarray(44));
    return result;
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
  const traceCpu = ['packaged-drive', 'season-drive', 'season-minute', 'season-transition', 'season-extended', 'season-three-minute'].includes(name) &&
    process.env.PLAYABILITY_CPU_TRACE === '1';
  const traceDiscWaits = scenario?.playability && process.env.PLAYABILITY_TRACE_DISC_WAITS === '1';
  const fieldArt = process.env.PLAYABILITY_FIELD_ART !== '0';
  const state = scenario?.state ?? 'hd-verify.state';
  const card = scenario ? scenario.card : 'hd-verify.ps2';
  const stop = scenario?.stop ?? (navigate ? 2300 : 2270);
  // Readbacks block the graphics queue. Keep them out of cadence runs.
  const checkFields = process.env.PLAYABILITY_CHECK_PIXELS !== '1' ? [] :
    name === 'season-ucla' ? Array.from({length:24}, (_,i)=>8320+100*i) :
    name === 'season-transition' ? [9880, 10380, 10440, 10460, 10474, 10480, 10482, 10486, 10492, 10512, 10560, 10740] :
    name === 'season-offense' ? [4500, 7200, 7505, 7995, 8564, 9267, 9491, 10379, 12092, 13440, 15000, 16200] :
    ['season-drive', 'season-minute', 'season-transition', 'season-extended', 'season-three-minute'].includes(name)
    ? [9880, 9935, 9941, 10000, 10136, 10400, 10650, 10740, 11480, 12500, 12860, 13160, 13220, 13340, 13440,
       14040, 14640, 15240, 15840, 16440, 17040, 17640, 18240, 18840, 19440, 20040, 20640]
        .filter(field => field <= stop)
    : [];
  mode.search = new URLSearchParams({ state, aspect: '16:9', PS2_SCALE: scenario?.scale ?? '2', pad: 'keys' });
  if (scenario?.reset) {
    mode.searchParams.delete('state');
    // A cold-boot WAV can exceed 50 MB. Separate live playback timing
    // from the final recording write, while keeping parity probes intact.
    if (name !== 'season-offense' || process.env.PLAYABILITY_PCM_DIGEST !== '0') {
      mode.searchParams.set('PS2_DUMP_AUDIO_TAIL', '1');
      mode.searchParams.set('PS2_DUMP_AUDIO', '/probe-audio.wav');
    }
  }
  if ((scenario?.playability || Object.hasOwn(campusScenes, name)) && process.env.PLAYABILITY_PCM_DIGEST === '1')
    mode.searchParams.set('PS2_DUMP_AUDIO', '/probe-audio.wav');
  const outputHeight = scenario?.playability && process.env.PLAYABILITY_OUTPUT_HEIGHT === '480' ? '480' : '720';
  mode.searchParams.set('output', outputHeight);
  // The launcher uses these same presses to hold off live controller polling.
  for (const press of scenario?.presses ?? []) mode.searchParams.append('press', press);
  if (scenario?.playability) {
    if (traceDiscWaits) mode.searchParams.set('PS2_WEB_DISC_WAITS', '1');
    if (process.env.PLAYABILITY_CATCHUP_MS !== undefined) {
      const ms = Number(process.env.PLAYABILITY_CATCHUP_MS);
      assert.ok(Number.isFinite(ms) && ms >= 0 && ms <= 100);
      mode.searchParams.set('PS2_WEB_CATCHUP_MS', String(ms));
    }
    if (process.env.PLAYABILITY_LINEUP_CACHE === '0' || Number(process.env.PLAYABILITY_DISC_DELAY_MS))
      mode.searchParams.set('PS2_LINEUP_CACHE', '0');
    if (process.env.PLAYABILITY_SPEECH_CACHE === '0') mode.searchParams.set('PS2_SPEECH_CACHE', '0');
    // Artificial delay wraps the asynchronous reader only.
    if (process.env.PLAYABILITY_LOCAL_DISC === '0' || Number(process.env.PLAYABILITY_DISC_DELAY_MS))
      mode.searchParams.set('PS2_LOCAL_DISC', '0');
    else if (process.env.PLAYABILITY_LOCAL_DISC === '1') mode.searchParams.set('PS2_LOCAL_DISC', '1');
    if (process.env.PLAYABILITY_DISC_PREDICT === '0' || Number(process.env.PLAYABILITY_DISC_DELAY_MS))
      mode.searchParams.set('PS2_DISC_PREDICT', '0');
    else if (process.env.PLAYABILITY_DISC_PREDICT === '1') mode.searchParams.set('PS2_DISC_PREDICT', '1');
    if (process.env.PLAYABILITY_VU0_INTERPRET === '1') mode.searchParams.set('PS2_VU0_INTERPRET', '1');
    if ((!brand?.packaged && name !== 'stock-drive') || process.env.PLAYABILITY_LOOP_PROFILE === '1') {
      mode.searchParams.set('statslog', '');
      mode.searchParams.set('PS2_WEB_LOOP_PROFILE', '1');
    }
    if (decodeThreads !== undefined) mode.searchParams.set('PS2_DECODE_THREADS', String(decodeThreads));
    if (process.env.PLAYABILITY_PARALLEL_HASH === '1') mode.searchParams.set('PS2_PARALLEL_TEXTURE_HASH', '1');
    if (process.env.PLAYABILITY_UPLOAD_RING) mode.searchParams.set('PS2_UPLOAD_RING', process.env.PLAYABILITY_UPLOAD_RING);
    if (process.env.PLAYABILITY_TEXTURE_DECODE !== undefined) {
      assert.ok(['0', '1'].includes(process.env.PLAYABILITY_TEXTURE_DECODE));
      mode.searchParams.set('PS2_DECODE', process.env.PLAYABILITY_TEXTURE_DECODE);
    }
    if (process.env.PLAYABILITY_DECODE_COVERAGE) mode.searchParams.set('PS2_DECODE_MIN_COVERAGE', process.env.PLAYABILITY_DECODE_COVERAGE);
    if (process.env.PLAYABILITY_GPU_FIELDS && scenario.timing) {
      const range = process.env.PLAYABILITY_GPU_FIELDS.split(',').map(Number);
      assert.ok(range.length === 2 && range.every(Number.isSafeInteger) && range[0] >= scenario.timing &&
        range[1] <= stop && range[1] > range[0] && range[1] - range[0] <= 60, 'Expected up to 60 timed fields');
      mode.searchParams.set('PS2_GPU_PROFILE', range.join(',') + ',/gpu-fields.txt');
    }
    if (process.env.PLAYABILITY_DENSE_TILE) {
      assert.ok(['0', '1', '2', '4'].includes(process.env.PLAYABILITY_DENSE_TILE));
      mode.searchParams.set('PS2_DENSE_TILE', process.env.PLAYABILITY_DENSE_TILE);
    }
    if (process.env.PLAYABILITY_FOG_MODULATE === '1') mode.searchParams.set('PS2_RASTER_FOG_MODULATE', '1');
    if (process.env.PLAYABILITY_RASTER_TILE) mode.searchParams.set('PS2_RASTER_TILE', process.env.PLAYABILITY_RASTER_TILE);
  }
  if (brand?.interlace === 'current') mode.searchParams.set('PS2_NO_DEINTERLACE', '1');
  if (!card) mode.searchParams.set('nocard', '');
  await call('Page.navigate', { url: mode.href });
  await call('Page.bringToFront');
  await wait(`location.href === ${JSON.stringify(mode.href)} && document.readyState === 'complete' && typeof Module !== 'undefined' && Module.buildInfo?.isoBoot && !${exists('choose-disc')}?.disabled`);
  if (mode.searchParams.has('PS2_WEB_CATCHUP_MS')) {
    const limit = await read('Module.ENV.PS2_WEB_CATCHUP_MS');
    assert.equal(limit, mode.searchParams.get('PS2_WEB_CATCHUP_MS'));
    console.log('Verified presentation catch-up limit',limit);
  }
  if (scenario?.presses?.length) {
    const end = Math.max(...scenario.presses.map(spec => {
      const [field, , duration = '6'] = spec.split(':');
      return Number(field) + Number(duration);
    }));
    assert.equal(await read('scriptedEnd'), end, 'live input must respect the last scripted release');
  }
  if (name.startsWith('season-')) {
    assert.ok(await read('seasonEdition && modernJerseys.checked && fieldLogos.checked'),
      'The season edition must start with 2026 uniforms and fields enabled');
    if (process.env.PLAYABILITY_STOCK_ROSTER === '1') {
      await read('openingRoster.checked=false');
    }
    const announcer=process.env.PLAYABILITY_ANNOUNCER;
    if (announcer) {
      assert.ok(['off','voice','captions'].includes(announcer));
      await read(`(() => {
        const mode=document.getElementById('stadium-mode');
        mode.value=${JSON.stringify(announcer)};
        mode.dispatchEvent(new Event('change'));
        window.stadiumCalls=[];
        if (mode.value==='voice' && window.speechSynthesis) {
          const synth=window.speechSynthesis;
          const speak=synth.speak.bind(synth);
          window.stadiumSpeech=[];
          synth.speak=line=>{
            if (!line.voice?.localService) throw Error('Unexpected nonlocal stadium voice');
            for (const type of ['start','end','error']) line.addEventListener(type,event=>{
              stadiumSpeech.push([type,Module.submittedField,line.voice.name,line.text,event.error || null,line.volume]);
            });
            speak(line);
          };
        }
        const banner=document.getElementById('stadium-call');
        new MutationObserver(()=>{
          if (!banner.hidden) stadiumCalls.push([Module.submittedField,banner.firstElementChild.textContent,
            banner.lastElementChild.textContent]);
        }).observe(banner,{childList:true,subtree:true});
      })()`);
      if (process.env.PLAYABILITY_VOICE_PREVIEW==='1') {
        assert.equal(announcer,'voice');
        await read("document.getElementById('launch-settings').click()");
        await wait("document.getElementById('stadium-preview').getClientRects().length>0");
        const selected=await read(`(() => {
          const picker=document.getElementById('stadium-voice');
          const level=document.getElementById('stadium-volume');
          picker.selectedIndex=1;
          picker.dispatchEvent(new Event('change'));
          level.value='0.5';
          level.dispatchEvent(new Event('change'));
          document.getElementById('stadium-preview').click();
          return JSON.parse(picker.value)[2];
        })()`);
        await wait("stadiumSpeech.some(e=>e[0]==='end'||e[0]==='error')");
        const preview=await read('stadiumSpeech.splice(0)');
        assert.deepEqual(preview.map(e=>e[0]),['start','end']);
        assert.ok(preview.every(e=>e[2]===selected && e[5]===0.5 && !e[4]));
        assert.equal(await read("document.getElementById('stadium-preview').textContent"),'Preview voice');
        console.log('Local preview completed at 50% volume',selected);
        await read("document.getElementById('settings-close').click()");
      }
    }
  }
  const colors = {
    'season-ucf-road': { knights: 1 },
    'season-lsu-white': { lsu: 1, wildcats: 1, cardinals: 1 },
    'season-powder': { 'rebel-shirt': 3, 'rebel-shell': 1, 'rebel-pants': 1 },
    'season-red': { 'rebel-shirt': 1, 'rebel-shell': 2 },
    'season-rebels-white': { 'rebel-shirt': 2, 'rebel-shell': 3 },
    'season-tech-road': { jackets: 2 }, 'season-tech-gold': { jackets: 1 }, 'season-tcu-black': { frogs: 1 },
  };
  if (colors[name]) {
    assert.equal(await read('kitSelectors.length'), await read('Object.keys(kitOptions).length'));
    for (const [id, index] of Object.entries(colors[name])) {
      await read(`document.getElementById('kit-${id}').selectedIndex = ${index}`);
    }
  }
  if (name.startsWith('season-psu-')) {
    assert.ok(await read('!psuAlternate.disabled && !document.getElementById("psu-alternate-label").hidden'));
    await read('psuAlternate.checked = ' + (name === 'season-psu-alt'));
  }
  if (name === 'season-drive') {
    const guide = await read(`(async () => {
      document.getElementById('launch-conferences').click();
      const league = document.getElementById('season-league');
      const school = document.getElementById('season-school');
      const focused = document.activeElement === league;
      const old = league.value, selected = school.value;
      const names = value => {
        league.value = value;
        league.dispatchEvent(new Event('change'));
        return Array.from(school.options, option => option.text);
      };
      const featured = names('featured'), second = names('second'), all = names('all'), fcs = names('fcs'), acc = names('ACC'), sec = names('SEC');
      const summary = document.getElementById('season-summary');
      const mark = document.getElementById('season-mark');
      const select = (group, team) => {
        const index = names(group).indexOf(team);
        if (index < 0) throw Error('Missing team ' + team);
        school.selectedIndex = index;
        school.dispatchEvent(new Event('change'));
        return { text: summary.textContent, hidden: mark.hidden, position: mark.style.backgroundPosition };
      };
      const preview = document.getElementById('guide-marks')?.content;
      let profiles;
      if (preview) {
        const sheet = new Image();
        sheet.src = preview;
        await sheet.decode();
        profiles = { size: [sheet.width, sheet.height], unavailable: select('all', 'Charlotte (unavailable)'),
          florida: select('SWAC', 'Florida A&M'), unc: select('second', 'North Carolina') };
      }
      names(old);
      school.value = selected;
      school.dispatchEvent(new Event('change'));
      document.getElementById('settings-close').click();
      return { focused, featured, second, all, fcs, acc, sec, profiles, jerseys: modernJerseys.checked };
    })()`);
    assert.ok(guide.focused && guide.jerseys);
    if (guide.profiles) {
      const {size, unavailable, florida, unc} = guide.profiles;
      assert.deepEqual(size, [1536, 1248]);
      assert.ok(unavailable.hidden && unavailable.text.includes('Absent from the disc'));
      assert.ok(!florida.hidden && florida.text.includes('FCS · SWAC'));
      assert.equal(florida.position, '-832px -448px');
      assert.ok(!unc.hidden && unc.text.includes('Tier 2'));
      assert.equal(unc.position, '-832px -192px');
    }
    assert.equal(guide.featured.length, 17);
    for (const team of ['Georgia', 'LSU', 'Oregon', 'Penn State', 'Tennessee']) assert.ok(guide.featured.includes(team));
    assert.deepEqual(guide.second.sort(), ['Georgia Tech', 'North Carolina', 'USF', 'Washington']);
    assert.equal(guide.fcs.length, 67);
    assert.ok(guide.fcs.includes('Florida A&M') && guide.fcs.includes('Idaho'));
    assert.equal(guide.all.length, 138);
    assert.equal(guide.all.filter(name => name.endsWith('(unavailable)')).length, 9);
    for (const team of ['Florida State', 'Miami', 'Clemson']) assert.ok(guide.acc.includes(team));
    assert.ok(guide.sec.includes('Ole Miss') && guide.sec.includes('Texas'));
    if (process.env.PLAYABILITY_GUIDE_PREVIEW === '1') {
      await read(`(() => {
        document.getElementById('launch-conferences').click();
        const league = document.getElementById('season-league');
        league.value = 'second';
        league.dispatchEvent(new Event('change'));
        return new Promise(done => requestAnimationFrame(() => requestAnimationFrame(() => done(true))));
      })()`);
      const shot = await call('Page.captureScreenshot', { format: 'png' });
      await writeFile(resolve(directory, 'conference-guide.png'), Buffer.from(shot.data, 'base64'));
      await read("document.getElementById('settings-close').click()");
    }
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
    // Exercise the player default on season runs. The older probes use
    // a fixed 80 ms control for comparability with their baseline.
    const buffer = process.env.PLAYABILITY_AUDIO_MS ?? (name.startsWith('season-') ? null : '80');
    if (buffer !== null) {
      const selectedBuffer = await read(`(() => {
        const control = ${exists('audio-buffer')};
        control.value = ${JSON.stringify(buffer)};
        if (control.value) control.dispatchEvent(new Event('change'));
        return control.value;
      })()`);
      assert.ok(buffer && selectedBuffer === buffer, 'Unsupported audio buffer: ' + buffer);
    }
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
    if (${Boolean(brand?.packaged || name === 'stock-drive')}) {
      bundledLogos.checked = ${Boolean(brand?.packaged)};
      bundledLogos.dispatchEvent(new Event('change'));
      fieldLogos.checked = ${Boolean(brand?.packaged && fieldArt)};
      if (typeof seasonEdition !== 'undefined' && seasonEdition) {
        if (${!name.startsWith('season-')}) modernJerseys.checked = false;
        fieldMarkings.checked = false;
      }
    }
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
      const bytes = new Uint8Array(await response.arrayBuffer());
      if (${Boolean(scenario?.reset)}) {
        const digest = await crypto.subtle.digest('SHA-256', bytes);
        Module.probeCardHash = Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('');
        if (Module.probeCardHash !== '9bb456c94db092b62141c46cdc712899bf6ed0a6155016a815c22d9548932aa3')
          throw Error('Use the reference audit card for reset playback');
        Module.ps2CardSaved = () => {};
      }
      FS.writeFile('/memcard/Mcd001.ps2', bytes);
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
      if (${Boolean(scenario?.reset)} && Module.applyStockRoster) {
        const apply = Module.applyStockRoster;
        Module.applyStockRoster = live => {
          const field = Module._ps2web_frames();
          const start = performance.now();
          apply(live);
          Module.probeRosterTiming = {field, ms: performance.now() - start};
        };
      }
      const onFrame = Module.onFrame;
      const checkFields = new Set(${JSON.stringify(checkFields)});
      if (checkFields.size) Module.pixelChecks = {};
      if (${process.env.PLAYABILITY_FIELD_COSTS === '1'}) Module.probeFieldCosts = [];
      Module.probeFrameTimes = [];
      Module.probeRefreshTimes = [];
      const held = ${process.env.PLAYABILITY_FIELD_COSTS === '1'} ? [] : null;
      Module.probeHeldFields = held;
      let previousRefreshField;
      Module.probeAnimationTimes = [];
      Module.probeAudioTimeline = [];
      // Record every callback. The cadence checker counts a field once,
      // while the clock audit needs repeats to distinguish held frames.
      const sampleRefresh = animationTime => {
        const field = Module.submittedField;
        if (field >= ${scenario?.timing ?? 0}) {
          const arrival = performance.now();
          Module.probeRefreshTimes.push([field, arrival]);
          // Rendering idle includes both an empty work queue and the wait
          // for the browser to acknowledge the last presented field.
          if (held && field === previousRefreshField) {
            held.push({field, arrival, emulated:Module._ps2web_frames(),
              acknowledgementPending:Module.shownPending === true,
              queuedAudioMs:Module.audioQueuedMs()});
          }
          previousRefreshField = field;
          // Keep callback arrival separate from the animation timeline.
          Module.probeAnimationTimes.push([field, animationTime]);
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
          if (Module.probeFieldCosts) {
            Module.probeFieldCosts.push([field, Module._ps2web_frames(), Module._ps2web_gpu_ms(),
              Module._ps2web_idle_ms(0), Module._ps2web_idle_ms(1), Module.audioQueuedMs()]);
          }
          if (checkFields.delete(field)) {
            const {width, height} = Module.canvas;
            if (width !== 1280 || height !== 720) throw Error('Expected 720p field ' + field);
            const ctx = new OffscreenCanvas(width, height).getContext('2d');
            ctx.drawImage(Module.canvas, 0, 0);
            const rgba = ctx.getImageData(0, 0, width, height).data;
            const words = new Uint32Array(rgba.buffer);
            if (words.every(word => word === words[0])) throw Error('Empty canvas at field ' + field);
            Module.pixelChecks[field] = crypto.subtle.digest('SHA-256', rgba).then(hash =>
              Array.from(new Uint8Array(hash), byte => byte.toString(16).padStart(2, '0')).join(''));
          }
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
  if (process.env.PLAYABILITY_DISPLAY_CLOCK) {
    assert.ok(['sync','native'].includes(process.env.PLAYABILITY_DISPLAY_CLOCK));
    await read(`(() => {
      const control = document.getElementById('display-rate');
      if (!control || control.disabled || document.getElementById('display-clock').hidden) throw Error('Playback timing unavailable');
      control.value = ${JSON.stringify(process.env.PLAYABILITY_DISPLAY_CLOCK)};
      control.dispatchEvent(new Event('change'));
    })()`);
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
    scenario?.reset ? Math.ceil(stop / 5) : name === 'season-ucla' ? 360 : name === 'season-three-minute' ? 1800 : name === 'season-extended' ? 1200 : name === 'season-minute' ? 600 : scenario?.playability && scenario.scale === '2' ? 360 : 180);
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
  // An invalid shader can still advance the emulated clock and produce
  // callbacks for blank frames. Never record that as a performance result.
  const gpuFailure = logs.find(line => /\[gpu\] error \d+:|Error while parsing WGSL/.test(line));
  if (gpuFailure) throw Error(name + ' renderer failed: ' + gpuFailure.slice(0, 300));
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
  if (name === 'stock-drive') {
    assert.equal(await read("FS.analyzePath('/game/team-art.bin').exists"), false);
  }
  if (brand?.packaged) {
    geometry.packagedUi = await read(`(() => {
      const file = FS.open('/game/team-art.bin', 'r');
      const header = new Uint8Array(20);
      try {
        if (FS.read(file, header, 0, header.length, 0) !== header.length) throw Error('Short artwork header');
      } finally { FS.close(file); }
      return { groups: header[8], textureKeys: new DataView(header.buffer).getUint32(16,true), xbox: Module.hdLetteredPrepared, status: hdUiStatus.textContent };
    })()`);
    const xbox = Boolean(brand.isoUi && !scenario?.symbols);
    assert.equal(geometry.packagedUi.groups, 1 | (fieldArt ? 2 : 0) | (xbox || name.startsWith('season-') ? 4 : 0));
    assert.equal(Boolean(geometry.packagedUi.xbox), xbox);
    if (brand.isoUi) {
      for (const label of ['menu lettering', 'team headings', 'scoreboard numbers', 'HD start menu applied.'])
        assert.ok(geometry.packagedUi.status.includes(label), geometry.packagedUi.status);
    }
    assert.doesNotMatch(geometry.packagedUi.status, /Using upscaled ISO text/);
    const keys = geometry.packagedUi.textureKeys;
    assert.ok(keys > 0 && keys <= 8192);
    assert.ok(logs.some(line => line.includes('[gpu] NCAA team artwork ready (' + keys + ' texture keys)')),
      'Renderer did not load all ' + keys + ' mounted artwork entries');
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
  await captureFile(name + '.png', Buffer.from(data, 'base64'));
  if (checkFields.length) {
    geometry.fieldRgbaSha256 = await read(`(async () => {
      const result = {};
      for (const [field, digest] of Object.entries(Module.pixelChecks)) result[field] = await digest;
      return result;
    })()`);
    assert.deepEqual(Object.keys(geometry.fieldRgbaSha256).map(Number), checkFields);
    assert.ok(new Set(Object.values(geometry.fieldRgbaSha256)).size > 1, 'Frozen field capture');
    // Group flags alone cannot distinguish two different uniform packs.
    // Hash the actual mounted artwork only after the replay and screenshot.
    geometry.packagedUi.artSha256 = await read(`(async () => {
      const digest = await crypto.subtle.digest('SHA-256', FS.readFile('/game/team-art.bin'));
      return Array.from(new Uint8Array(digest), b => b.toString(16).padStart(2, '0')).join('');
    })()`);
  }
  if (mode.searchParams.has('PS2_GPU_PROFILE')) {
    const profile = await read("FS.readFile('/gpu-fields.txt', {encoding:'utf8'})");
    assert.ok(profile.length, 'No GPU timestamps recorded');
    await writeFile(resolve(directory, name + '-gpu.txt'), profile);
  }
  if (name.startsWith('season-')) {
    geometry.seasonAudio=await read(`({
      rosterEnabled:openingRoster.checked, openingPlayers:Module.openingPlayers ?? 0,
      rosterTiming:Module.probeRosterTiming,
      announcer:document.getElementById('stadium-mode')?.value || 'off',
      calls:window.stadiumCalls, speech:window.stadiumSpeech
    })`);
    // Read the native tables once after the timed replay, independent of the
    // launcher's reference list. Keep only names and slot identifiers.
    if (name === 'season-offense' && process.env.PLAYABILITY_CHECK_NAMES === '1') {
      geometry.openingMatch = await read(`(() => {
        const p = Module._ps2web_match_database();
        if (!p) throw Error('Missing match database');
        const bytes = Module.HEAPU8.slice(p, p + 0x27000);
        const teams = new Map(JSON.parse(document.getElementById('conference-data').content)
          .map(team => [team.id, team]));
        return matchRosters(bytes, teams).map(({school, players}) => ({
          id: school.id, name: school.name,
          rows: players.map(({pos, number, short}) => [pos, number, short])
        }));
      })()`);
    }
    if (process.env.PLAYABILITY_STOCK_ROSTER === '1') assert.equal(geometry.seasonAudio.openingPlayers,0);
  }
  const frameTimes = scenario?.timing ? await read('Module.probeFrameTimes') : undefined;
  if (scenario?.timing && process.env.PLAYABILITY_FIELD_COSTS === '1') {
    geometry.heldFields = await read('Module.probeHeldFields');
    const rows = await read('Module.probeFieldCosts');
    assert.equal(rows.length, frameTimes.length);
    rows.forEach(([field, emulated, gpu, emuIdle, renderIdle, queue], i) => {
      assert.equal(field, frameTimes[i][0]);
      assert.ok([emulated, gpu, emuIdle, renderIdle, queue].every(Number.isFinite));
      if (i) assert.ok(gpu >= rows[i-1][2], 'GPU clock went backwards at field ' + field);
    });
    geometry.fieldCosts = {columns:['field','emulated','gpuMs','emuIdleMs','renderIdleMs','queuedAudioMs'], rows};
  }
  if (scenario?.timing) geometry.allRefreshCallbacks = true;
  const animationTimes = scenario?.timing ? await read('Module.probeAnimationTimes') : undefined;
  const refreshTimes = scenario?.timing ? await read('Module.probeRefreshTimes') : undefined;
  const audio = scenario?.timing ? await read(`({first: Module.probeFirstAudio, last: Module.probeLastAudio,
    timeline: Module.probeAudioTimeline, mode: ${exists('audio-buffer')}?.value,
    sampleRate: typeof audio === 'object' ? audio?.sampleRate : null,
    state: typeof audio === 'object' ? audio?.state : null, bufferMs: Module.audioBufferMs})`) : undefined;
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
      const match = line.match(/\[disc-wait\] (\d+) ([\d.]+) ([\d.]+) (read|space|local)$/);
      assert.ok(match, 'Malformed worker ISO wait');
      return [Number(match[1]), Number(match[2]) - originMs, Number(match[3]) - originMs, match[4]];
    });
    assert.ok(geometry.discWaits.length, 'Expected ISO wait instrumentation during boot or replay');
    const direct = geometry.discWaits.some(row => row[3] === 'local');
    if (mode.searchParams.get('PS2_LOCAL_DISC') === '0') assert.equal(direct, false);
    else if (process.env.PLAYABILITY_LOCAL_DISC === '1') assert.ok(direct, 'Local ISO worker was not used');
  }
  if (scenario?.reset) {
    assert.equal(await read('Boolean(Module.startStateFile || Module.stateUrl)'), false);
    geometry.reset = {cardSha256: await read('Module.probeCardHash'), presses: scenario.presses};
  }
  if (mode.searchParams.has('PS2_DUMP_AUDIO')) {
    geometry.spu2Pcm = await capturePcmDigest(scenario?.reset);
  }
  return { ...geometry, loopProfile: mode.searchParams.has('PS2_WEB_LOOP_PROFILE'), iso: result.iso, logs, frameTimes, refreshTimes, animationTimes, audio, presentGpuMs };
}
const result = {};
const saveReport = () => streamCapture
  ? captureFile('browser-report.json.gz',gzipSync(JSON.stringify(result)))
  : writeFile(resolve(directory, 'browser-report.json'), JSON.stringify(result, null, 2) + '\n');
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
  for (const [name, [scene, stop, presses]] of Object.entries(campusScenes)) {
    if (selected.includes(name)) trials.push([name, false, '', false, {
      packaged: true, isoUi: false, interlace: 'default',
      scenario: { state: scene + '.state', card: scene + '.ps2', stop, presses, scale: '1',
        timing: name === 'season-ucla' ? 8190 : undefined },
    }]);
  }
  for (const [name, stop] of [['season-reset', 2400], ['season-offense', 16200]]) {
    if (!selected.includes(name)) continue;
    let presses = ['1260:start'];
    if (name === 'season-offense') {
      const fixture = new URL('../tests/fixtures/spu2-offensive-exhibition-audit.json', import.meta.url);
      const audit = JSON.parse(await readFile(fixture, 'utf8'));
      // lup issues the same zero-valued left Y axis as the native --axis script.
      assert.deepEqual(audit.axis, ['6900:ly:0:180']);
      presses = [...audit.press, '6900:lup:180'];
    }
    trials.push([name, false, '', false, { packaged: true, isoUi: false, interlace: 'default', scenario: {
      reset: true, card: 'reference-card.ps2', stop, timing: 1, scale: '1', playability: true, presses,
    } }]);
  }
  // Let the play clock expire without choosing a play. The normal
  // drive selects one early and never reaches this scene transition.
  if (selected.includes('season-transition')) {
    trials.push(['season-transition', false, '', false, { packaged:true, isoUi:false, interlace:'default', scenario:{
      state:'motion-possession.state', card:'motion-return-card.ps2', stop:10740, timing:9840, scale:'1',
      playability:true, presses:[],
    } }]);
  }
  for (const [name, stop] of [['season-minute', 13440], ['season-extended', 17040], ['season-three-minute', 20640]]) {
    if (!selected.includes(name)) continue;
    // Keep the same first play, then continue acknowledging prompts and
    // calling plays. Count every field including the initial transition.
    const presses = ['9827:cross:12', '9865:cross:12'];
    for (let field = 10750; field < stop - 20; field += 90) presses.push(field + ':cross:10');
    trials.push([name, false, '', false, { packaged: true, isoUi: false, interlace: 'default', scenario: {
      state: 'motion-possession.state', card: 'motion-return-card.ps2', stop, timing: 9840, scale: '1',
      playability: true, presses,
    } }]);
  }
  for (const name of ['defensive-drive', 'stock-drive', 'logos-drive', 'season-drive', 'season-lsu-white', 'packaged-drive']) {
    if (!selected.includes(name)) continue;
    const packaged = name !== 'defensive-drive' && name !== 'stock-drive';
    const fullArt = name === 'packaged-drive';
    trials.push([name, fullArt, '', false, { packaged, isoUi: fullArt, interlace: name === 'defensive-drive' ? 'blend' : 'default', scenario: {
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
      if (!streamCapture) await saveReport();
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
