// The Featherfall bus: a local WebSocket server that lets the "brain"
// (speech, predictor, model cascade, later in Python) drive the overlay.
// Security: listens on 127.0.0.1 only, on a random port, and every client
// must present a secret token that is written to a file only this user can read.

// Protocol: client sends {req: <number>, op: ..., ...}; server answers {req, ok, error?}.
// Server can also push {event: ...} (hotkeys, stop).
const { WebSocketServer } = require('./vendor/ws');      // comes with Featherfall: nothing to install
const crypto = require('crypto');
const fs = require('fs');
const path = require('path');

function startBus({ userDataDir, onMessage }) {
  const token = crypto.randomBytes(24).toString('hex');
  const wss = new WebSocketServer({ host: '127.0.0.1', port: 0, maxPayload: 256 * 1024 });
  const clients = new Set();

  wss.on('connection', (ws, req) => {
    const url = new URL(req.url, 'http://127.0.0.1');
    const given = url.searchParams.get('token') || '';
    const ok = given.length === token.length &&
      crypto.timingSafeEqual(Buffer.from(given), Buffer.from(token));
    if (!ok) { ws.close(4401, 'bad token'); return; }

    clients.add(ws);
    ws.on('close', () => clients.delete(ws));
    ws.on('message', async (raw) => {
      let msg;
      try { msg = JSON.parse(raw.toString()); } catch { return reply(ws, null, false, 'invalid JSON'); }
      try {
        await onMessage(msg);
        reply(ws, msg.req, true);
      } catch (err) {
        reply(ws, msg.req, false, String(err.message || err));
      }
    });
  });

  return new Promise((resolve, reject) => {
    wss.on('error', reject);
    wss.on('listening', () => {
      const { port } = wss.address();
      fs.mkdirSync(userDataDir, { recursive: true });
      const file = path.join(userDataDir, 'bus.json');
      fs.writeFileSync(file, JSON.stringify({ port, token, app: path.join(__dirname, '..') }), { mode: 0o600 });
      resolve({
        port,
        file,
        broadcast(event) {
          const data = JSON.stringify(event);
          for (const c of clients) if (c.readyState === 1) c.send(data);
        },
        close() { wss.close(); try { fs.unlinkSync(file); } catch {} },
      });
    });
  });
}

function reply(ws, req, ok, error) {
  if (ws.readyState !== 1) return;
  ws.send(JSON.stringify(error ? { req, ok, error } : { req, ok }));
}

module.exports = { startBus };
