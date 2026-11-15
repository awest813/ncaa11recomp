// Sample the local player's main thread and pthread workers through Chrome CDP.
// Usage: node scripts/profile_web.mjs OUTPUT_DIR [seconds=15] [port=9333]
import fs from 'node:fs/promises';
import path from 'node:path';
const [out, duration = '15', port = '9333'] = process.argv.slice(2);
const seconds = Number(duration);
if (!out || !Number.isFinite(seconds) || seconds < 1 || seconds > 300)
  throw Error('usage: profile_web.mjs OUTPUT_DIR [seconds 1..300] [port=9333]');
await fs.mkdir(out, { recursive: true });
const targets = (await (await fetch(`http://127.0.0.1:${port}/json/list`)).json())
  .filter(t => ['page', 'worker'].includes(t.type) && t.webSocketDebuggerUrl);
if (!targets.length) throw Error('No page/worker targets');
const pageTarget = targets.find(t => t.type === 'page');
function connect(target) {
  const ws = new WebSocket((target.type === 'worker' ? pageTarget : target).webSocketDebuggerUrl), pending = new Map(); let serial = 0;
  let session;
  const ready = new Promise((resolve, reject) => {
    ws.addEventListener('open', resolve, { once: true }); ws.addEventListener('error', reject, { once: true });
  });
  ws.addEventListener('message', event => {
    const result = JSON.parse(event.data), item = pending.get(result.id);
    if (!item) return;
    clearTimeout(item.timer); pending.delete(result.id);
    result.error ? item.reject(Error(JSON.stringify(result.error))) : item.resolve(result.result);
  });
  const raw = async (method, params = {}, sessionId) => {
    await ready;
    return new Promise((resolve, reject) => {
      const id = ++serial, timer = setTimeout(() => { pending.delete(id); reject(Error(`${target.id}: ${method} timed out`)); }, 5000);
      pending.set(id, { resolve, reject, timer }); ws.send(JSON.stringify({ id, method, params, sessionId }));
    });
  };
  return { target, ws, async send(method, params = {}) {
    if (target.type === 'worker') {
      session ||= raw('Target.attachToTarget', { targetId: target.id, flatten: true });
      return raw(method, params, (await session).sessionId);
    }
    return raw(method, params);
  } };
}
const clients = targets.map(connect), summary = [];
try {
  const starts = await Promise.allSettled(clients.map(async c => {
    if (c.target.type === 'page') await c.send('Emulation.setFocusEmulationEnabled', { enabled: true });
    await c.send('Profiler.enable'); await c.send('Profiler.setSamplingInterval', { interval: 1000 });
    return c;
  }));
  const running = [];
  starts.forEach((result, index) => {
    if (result.status === 'fulfilled') running.push(result.value);
    else summary.push({ index, type: clients[index].target.type, target: clients[index].target.id, error: String(result.reason) });
  });
  if (!running.length) throw Error('No targets accepted CPU profiling');
  await Promise.all(running.map(c => c.send('Profiler.start')));
  await new Promise(resolve => setTimeout(resolve, seconds * 1000));
  await Promise.all(running.map(async c => {
    const index = clients.indexOf(c);
    const { profile } = await c.send('Profiler.stop');
    const file = `thread-${index}.cpuprofile`;
    await fs.writeFile(path.join(out, file), JSON.stringify(profile), { flag: 'wx' });
    const nodes = new Map(profile.nodes.map(n => [n.id, n])), self = new Map();
    for (let i = 0; i < (profile.samples?.length || 0); ++i) {
      const frame = nodes.get(profile.samples[i])?.callFrame;
      const name = frame?.functionName || `(anonymous ${frame?.url || ''})`;
      self.set(name, (self.get(name) || 0) + (profile.timeDeltas?.[i] || 0));
    }
    const totalUs = [...self.values()].reduce((a, b) => a + b, 0);
    summary.push({ index, type: c.target.type, target: c.target.id, url: c.target.url, file,
      samples: profile.samples?.length || 0, totalMs: totalUs / 1000,
      top: [...self].sort((a, b) => b[1] - a[1]).slice(0, 25).map(([name, us]) => ({ name, ms: us / 1000, percent: us * 100 / totalUs })) });
  }));
  summary.sort((a, b) => a.index - b.index);
  await fs.writeFile(path.join(out, 'summary.json'), JSON.stringify(summary, null, 2), { flag: 'wx' });
  console.log(JSON.stringify(summary.map(t => ({ ...t, top: t.top?.slice(0, 8) })), null, 2));
} finally { for (const c of clients) c.ws.close(); }
