// Demo client: proves an outside program (later: the Python brain) can drive Featherfall.
// Run Featherfall first (npm start), then in a second terminal: npm run demo
const fs = require('fs');
const os = require('os');
const path = require('path');
const WebSocket = require('ws');

function busFile() {
  if (process.env.FEATHERFALL_BUS) return process.env.FEATHERFALL_BUS;
  const base = process.platform === 'win32'
    ? process.env.APPDATA
    : process.platform === 'darwin'
      ? path.join(os.homedir(), 'Library', 'Application Support')
      : (process.env.XDG_CONFIG_HOME || path.join(os.homedir(), '.config'));
  return path.join(base, 'Featherfall', 'bus.json');
}

const file = busFile();
if (!fs.existsSync(file)) {
  console.error(`Featherfall isn't running (no ${file}). Start it with: npm start`);
  process.exit(1);
}
const { port, token } = JSON.parse(fs.readFileSync(file, 'utf8'));
const ws = new WebSocket(`ws://127.0.0.1:${port}/?token=${token}`);

let nextId = 1;
const pending = new Map();
const send = (cmd) => new Promise((resolve) => {
  const req = nextId++;
  pending.set(req, resolve);
  ws.send(JSON.stringify({ ...cmd, req }));
});

ws.on('message', (raw) => {
  const msg = JSON.parse(raw.toString());
  if (msg.event) return console.log('event:', msg);
  const done = pending.get(msg.req);
  if (done) { pending.delete(msg.req); done(msg); }
  if (!msg.ok) console.error('error:', msg.error);
});

ws.on('open', async () => {
  console.log('connected to Featherfall bus');
  await send({ op: 'clear' });
  await send({ op: 'status', mode: 'thinking', text: 'Brain connected' });
  await send({ op: 'say', text: 'This came from a separate program over the bus.', x: 200, y: 200 });
  await send({ op: 'path', id: 'squiggle', ttl: 6000,
    points: Array.from({ length: 60 }, (_, i) => [200 + i * 8, 320 + Math.sin(i / 4) * 40]) });
  await send({ op: 'point', x: 680, y: 320, label: 'Pointing works from outside too', ttl: 4000 });
  await send({ op: 'status', mode: 'idle', text: 'Ready' });
  setTimeout(() => ws.close(), 500);
});

ws.on('close', (code) => { if (code === 4401) console.error('Bad token. Restart Featherfall.'); });
ws.on('error', (e) => { console.error('Could not connect:', e.message); process.exit(1); });
