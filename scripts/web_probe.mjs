// Local browser smoke test, following the CDP workflow in awest813/DMC-Recomp.
// Requires Node 22+ and an isolated Chrome started with --remote-debugging-port.
import fs from 'node:fs/promises';
import path from 'node:path';
import { createHash } from 'node:crypto';

const args = process.argv.slice(2);
const url = args[0];
const option = (key, fallback) => {
  const at = args.indexOf(key);
  return at < 0 ? fallback : args[at + 1];
};
if (!url) throw new Error('usage: node scripts/web_probe.mjs URL [--seconds 20] [--out build/web-probe] [--port 9333]');
const seconds = Number(option('--seconds', '20'));
const out = option('--out', 'build/web-probe');
const card = option('--card', null);
const exportCard = option('--export-card', null);
const attach = args.includes('--attach');
const neutralInput = args.includes('--neutral-input');
const stopFile = option('--stop-file', null);
if (attach && card) throw new Error('--attach cannot replace the running game’s card');
const exists = async file => {
  try { await fs.stat(file); return true; } catch (error) { if (error.code === 'ENOENT') return false; throw error; }
};
if (stopFile && await exists(stopFile)) throw new Error('--stop-file already exists; use a new path');
if (exportCard && await exists(exportCard)) throw new Error('--export-card already exists; use a new path');
const port = Number(option('--port', '9333'));
const expectedCard = option('--expect-card', null);
const hashCard = args.includes('--card-hash') || !!expectedCard || !!exportCard;
if (expectedCard && !/^[a-f0-9]{64}$/i.test(expectedCard)) throw new Error('--expect-card must be a SHA-256 digest');
const keysFile = option('--keys', null);
const keyEvents = keysFile ? JSON.parse(await fs.readFile(keysFile, 'utf8')) : [];
const touchesFile = option('--touches', null);
const touchEvents = touchesFile ? JSON.parse(await fs.readFile(touchesFile, 'utf8')) : [];
if (neutralInput && (keyEvents.length || touchEvents.length || new URL(url).searchParams.has('press')))
  throw new Error('--neutral-input cannot be combined with scheduled gameplay input');
const dimensions = option('--viewport', null);
const screenshotTimes = option('--screens', '').split(',').filter(Boolean).map(Number);
if (screenshotTimes.some(ms => !Number.isSafeInteger(ms) || ms < 0 || ms > seconds * 1000)
    || new Set(screenshotTimes).size !== screenshotTimes.length)
  throw new Error('--screens must contain unique screenshot times in milliseconds within the probe duration');
const viewport = dimensions?.match(/^(\d+)x(\d+)$/)?.slice(1).map(Number);
if (dimensions && (!viewport || viewport.some(value => value < 1))) throw new Error('--viewport must be WIDTHxHEIGHT');
if (!Array.isArray(keyEvents) || keyEvents.some(event =>
  !Number.isFinite(event.ms) || event.ms < 0 || event.ms > seconds * 1000 ||
  typeof event.code !== 'string' || typeof event.down !== 'boolean'))
  throw new Error('--keys must name a JSON array of {ms, code, down} within the probe duration');
if (!Array.isArray(touchEvents) || touchEvents.some(event =>
  !Number.isFinite(event.ms) || event.ms < 0 || event.ms > seconds * 1000 ||
  !['touchStart', 'touchMove', 'touchEnd', 'touchCancel'].includes(event.type) ||
  !Array.isArray(event.points) || event.points.some(p => !Number.isFinite(p.x) || !Number.isFinite(p.y))))
  throw new Error('--touches must name a JSON array of {ms, type, points: [{x, y, id}]}');
const http = async endpoint => {
  const response = await fetch(`http://127.0.0.1:${port}${endpoint}`);
  if (!response.ok) throw new Error(`CDP HTTP ${response.status}`);
  return response.json();
};
const version = await http('/json/version');
const target = (await http('/json/list')).find(t => t.type === 'page');
if (!target) throw new Error('No test page in this Chrome profile');
const ws = new WebSocket(target.webSocketDebuggerUrl);
await new Promise((resolve, reject) => { ws.addEventListener('open', resolve, { once: true }); ws.addEventListener('error', reject, { once: true }); });
const pending = new Map(), errors = [], logs = [], samples = [];
const screenshots = [];
const heldKeys = new Set();
const keyDowns = new Map(), keyTransitions = [];
let focusEmulated = false;
let sequence = 0;
ws.addEventListener('message', event => {
  const message = JSON.parse(event.data);
  if (message.id && pending.has(message.id)) {
    const { resolve, reject, timeout } = pending.get(message.id);
    clearTimeout(timeout); pending.delete(message.id);
    if (message.error) reject(new Error(JSON.stringify(message.error)));
    else resolve(message.result);
  }
  if (message.method === 'Runtime.exceptionThrown') errors.push(message.params.exceptionDetails);
  if (message.method === 'Runtime.consoleAPICalled')
    logs.push({ type: message.params.type, text: message.params.args.map(a => a.value ?? a.description).join(' ') });
});
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++sequence;
  const timeout = setTimeout(() => { pending.delete(id); reject(new Error(`CDP timeout: ${method}`)); }, 15000);
  pending.set(id, { resolve, reject, timeout });
  ws.send(JSON.stringify({ id, method, params }));
});
const evaluate = async expression => {
  const response = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true, userGesture: true });
  if (response.exceptionDetails) throw new Error(response.exceptionDetails.text);
  return response.result?.value;
};
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const readCard = () => evaluate(`(async () => {
  let bytes;
  try { bytes = FS.readFile('/memcard/Mcd001.ps2'); } catch { return null; }
  const digest = await crypto.subtle.digest('SHA-256', bytes);
  return { bytes: bytes.length, sha256: [...new Uint8Array(digest)].map(x => x.toString(16).padStart(2, '0')).join('') };
})()`);
try {
  await send('Runtime.enable'); await send('Page.enable');
  // Keep newly loaded and attached headless sessions rendering. Reapply on
  // every connection: Chrome can reset session emulation after CDP disconnects.
  await send('Emulation.setFocusEmulationEnabled', { enabled: true });
  focusEmulated = true;
  if (viewport) await send('Emulation.setDeviceMetricsOverride', {
    width: viewport[0], height: viewport[1], deviceScaleFactor: 1, mobile: !!touchEvents.length,
  });
  if (touchEvents.length) await send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
  if (!attach) {
    await send('Page.navigate', { url });
    // The startup GPU check awaits animation frames. A hidden test page can
    // download every asset yet never become ready until it is foregrounded.
    await send('Page.bringToFront');
  }
  if (attach) {
    if (await evaluate('location.href') !== new URL(url).href) throw new Error('--attach URL does not match the running page');
    if (!await evaluate(`typeof Module !== 'undefined' && Module.running && Module._ps2web_frames() > 0`))
      throw new Error('--attach needs a running game');
  } else {
    let ready = false;
    for (let i = 0; i < 180 && !ready; ++i) {
      ready = await evaluate(`(() => { const b = document.getElementById('start'); return !!b && !b.disabled; })()`);
      if (!ready) await sleep(500);
    }
    if (!ready) throw new Error('The player did not become ready within 90 seconds');
  }
  const cardLoaded = hashCard ? await readCard() : undefined;
  if (expectedCard && cardLoaded?.sha256 !== expectedCard.toLowerCase())
    throw new Error('The card loaded from browser storage does not match --expect-card');
  if (card) await evaluate(`(async () => {
    const response = await fetch(${JSON.stringify(card)});
    if (!response.ok) throw new Error('Cannot read checkpoint memory card');
    const bytes = new Uint8Array(await response.arrayBuffer());
    if (bytes.length !== 8650752) throw new Error('Unexpected memory-card size');
    FS.writeFile('/memcard/Mcd001.ps2', bytes);
    await new Promise((resolve, reject) => FS.syncfs(false, error => error ? reject(error) : resolve()));
  })()`);
  const cardBefore = hashCard ? await readCard() : undefined;
  if (neutralInput) await evaluate(`(() => {
    const original = publishInput;
    const prevent = event => {
      if (!event.metaKey && !event.ctrlKey && (event.code in keyMap || stickKeys.has(event.code) || event.code === 'KeyF')) {
        event.preventDefault(); event.stopImmediatePropagation();
      }
    };
    window.probeNeutralInput = { original, prevent };
    window.addEventListener('keydown', prevent, true);
    window.addEventListener('keyup', prevent, true);
    publishInput = () => {
      keys.clear(); fingers.clear(); touchPad = neutralTouch();
      const focused = inputFocused; inputFocused = false;
      try { original(); } finally { inputFocused = focused; }
    };
    publishInput();
  })()`);
  if (!attach) await evaluate(`document.getElementById('start').click()`);
  if (keyEvents.length || touchEvents.length) {
    await send('Page.bringToFront');
    await evaluate(`document.getElementById('canvas').focus()`);
  }
  if (touchEvents.length) await evaluate(`(() => {
    window.probeTouches = [];
    for (const type of ['touchstart', 'touchmove', 'touchend'])
      window.addEventListener(type, e => probeTouches.push({ type, target: e.target.id || e.target.className,
        points: [...e.touches].map(t => ({ x: t.clientX, y: t.clientY })) }), { capture: true });
  })()`);
  const timeline = keyEvents.map(event => ({ ...event, kind: 'key' }))
    .concat(touchEvents.map(event => ({ ...event, kind: 'touch' })));
  for (const ms of screenshotTimes) timeline.push({ ms, kind: 'screenshot' });
  for (let i = 0; i < seconds; ++i) timeline.push({ ms: (i + 1) * 1000, kind: 'sample', second: i + 1 });
  timeline.sort((a, b) => a.ms - b.ms);
  const began = performance.now();
  let stopRequested = false;
  for (const event of timeline) {
    await sleep(Math.max(0, event.ms - (performance.now() - began)));
    if (event.kind === 'screenshot') {
      await fs.mkdir(path.dirname(out), { recursive: true });
      const capture = await send('Page.captureScreenshot', { format: 'png' });
      const file = `${out}.at-${event.ms}.png`;
      await fs.writeFile(file, Buffer.from(capture.data, 'base64'));
      screenshots.push({ ms: event.ms, elapsedMs: Math.round(performance.now() - began),
        frames: await evaluate('Module._ps2web_frames()'), path: path.resolve(file) });
      continue;
    }
    if (event.kind === 'touch') {
      await send('Input.dispatchTouchEvent', { type: event.type, touchPoints: event.points });
      continue;
    }
    if (event.kind === 'key') {
      const down = keyDowns.get(event.code);
      if (!event.down && down)
        await sleep(Math.max(0, down.at + event.ms - down.ms - performance.now()));
      if (event.down) heldKeys.add(event.code);
      await send('Input.dispatchKeyEvent', { type: event.down ? 'keyDown' : 'keyUp', code: event.code,
        key: event.key ?? event.code.replace(/^Key/, '').toLowerCase() });
      const at = performance.now();
      keyTransitions.push({ ms: event.ms, ackMs: Math.round(at - began), code: event.code, down: event.down });
      if (event.down) keyDowns.set(event.code, { ms: event.ms, at });
      else { heldKeys.delete(event.code); keyDowns.delete(event.code); }
      continue;
    }
    const state = await evaluate(`({
      sampledAtMs: performance.now(),
      isolated: crossOriginIsolated, webgpu: !!navigator.gpu,
      focused: document.hasFocus(),
      visibility: document.visibilityState,
      input: typeof touchPad === 'object' ? { focused: inputFocused, keys: [...keys], touch: touchPad,
        fingers: fingers.size, pads: players.map(p => p.pad) } : null,
      frames: typeof Module._ps2web_frames === 'function' ? Module._ps2web_frames() : 0,
      audioMs: typeof Module._ps2web_audio_queued_ms === 'function' ? Module._ps2web_audio_queued_ms() : 0,
      audio: typeof audioDiagnostics === 'object' ? { ...audioDiagnostics, state: audio?.state, targetMs: Module.audioBufferMs } : null,
      cardStorage: typeof cardRevision === 'number' ? { revision: cardRevision, stored: cardStored, syncing: cardSyncing, failed: cardFailed } : null,
      halted: typeof haltReason === 'string' ? haltReason : '',
      status: document.getElementById('status')?.textContent,
      stats: document.getElementById('stats')?.textContent,
      help: document.getElementById('help')?.textContent
    })`);
    samples.push(state);
    console.log(JSON.stringify({ second: event.second, ...state }));
    if (stopFile && await exists(stopFile)) { stopRequested = true; break; }
  }
  await fs.mkdir(path.dirname(out), { recursive: true });
  const screenshot = await send('Page.captureScreenshot', { format: 'png' });
  await fs.writeFile(out + '.png', Buffer.from(screenshot.data, 'base64'));
  const deliveredTouches = touchEvents.length ? await evaluate('window.probeTouches') : [];
  const cardAfter = hashCard ? await readCard() : undefined;
  let exportedCard;
  if (exportCard) {
    const encoded = await evaluate(`(() => {
      const bytes = FS.readFile('/memcard/Mcd001.ps2');
      let text = '';
      for (let i = 0; i < bytes.length; i += 32768)
        text += String.fromCharCode(...bytes.subarray(i, i + 32768));
      return btoa(text);
    })()`);
    const bytes = Buffer.from(encoded, 'base64');
    const sha256 = createHash('sha256').update(bytes).digest('hex');
    if (bytes.length !== 8650752 || sha256 !== cardAfter?.sha256)
      throw new Error('Card changed during export or has an unexpected size');
    await fs.mkdir(path.dirname(exportCard), { recursive: true });
    await fs.writeFile(exportCard, bytes, { flag: 'wx' });
    exportedCard = { path: path.resolve(exportCard), bytes: bytes.length, sha256 };
  }
  await fs.writeFile(out + '.json', JSON.stringify({ url, attach, neutralInput, focusEmulated, stopRequested, browser: version.Browser, viewport, cardLoaded, cardBefore, cardAfter,
    exportedCard, keyEvents, keyTransitions, touchEvents, deliveredTouches, screenshots, samples, errors, logs }, null, 2));
  if (errors.length) throw new Error(`${errors.length} browser exceptions; see ${out}.json`);
  if (samples.some(sample => sample.halted)) throw new Error(`Emulation halted; see ${out}.json`);
  if (!samples.at(-1)?.isolated) throw new Error('The player is not cross-origin isolated');
  if (!(samples.at(-1)?.frames > samples[0]?.frames)) throw new Error('No emulation progress during the probe');
  if (samples.length >= 5 && !(samples.at(-1)?.frames > samples.at(-5)?.frames)) throw new Error('Emulation stopped progressing near the end of the probe');
  console.log(`Browser smoke test passed; captures: ${out}.{png,json}`);
} catch (error) {
  // Startup failures need the same evidence as failures after gameplay begins.
  // Keep this separate so it cannot overwrite a successful earlier report.
  await fs.mkdir(path.dirname(out), { recursive: true });
  const page = await evaluate(`({url:location.href,visibility:document.visibilityState,status:document.getElementById('status')?.textContent,
    help:document.getElementById('help')?.textContent,
    resources:performance.getEntriesByType('resource').map(r=>({url:r.name,ms:r.duration,bytes:r.decodedBodySize}))})`).catch(() => null);
  await fs.writeFile(out + '.failure.json', JSON.stringify({ url, focusEmulated, failure: String(error), page, keyTransitions, screenshots, samples, errors, logs }, null, 2));
  const screenshot = await send('Page.captureScreenshot', { format: 'png' }).catch(() => null);
  if (screenshot) await fs.writeFile(out + '.failure.png', Buffer.from(screenshot.data, 'base64'));
  throw error;
} finally {
  if (neutralInput) await evaluate(`(() => {
    const saved = window.probeNeutralInput;
    if (!saved) return;
    publishInput = saved.original;
    window.removeEventListener('keydown', saved.prevent, true);
    window.removeEventListener('keyup', saved.prevent, true);
    delete window.probeNeutralInput; releaseInput();
  })()`).catch(() => {});
  for (const code of heldKeys) await send('Input.dispatchKeyEvent', { type: 'keyUp', code }).catch(() => {});
  if (touchEvents.length) await send('Input.dispatchTouchEvent', { type: 'touchCancel', touchPoints: [] }).catch(() => {});
  if (!args.includes('--keep-open')) await send('Page.navigate', { url: 'about:blank' }).catch(() => {});
  if (viewport) await send('Emulation.clearDeviceMetricsOverride').catch(() => {});
  if (touchEvents.length) await send('Emulation.setTouchEmulationEnabled', { enabled: false }).catch(() => {});
  if (focusEmulated && !args.includes('--keep-open'))
    await send('Emulation.setFocusEmulationEnabled', { enabled: false }).catch(() => {});
  ws.close();
}
