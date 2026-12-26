// Featherfall main process: creates the see-through overlay, the hotkeys, the bus, the icon next to the clock and the key window.
const { app, BrowserWindow, Menu, Tray, globalShortcut, ipcMain, nativeImage, screen, shell } = require('electron');
const path = require('path');
const { startBus } = require('./bus');

const HOTKEYS = {
  talk: 'CommandOrControl+Shift+Space', // start/stop listening (the brain hears this event)
  stop: 'CommandOrControl+Shift+X',     // kill switch: clear everything, go idle
  demo: 'CommandOrControl+Shift+D',     // built-in demo of pointing and drawing
  quit: 'CommandOrControl+Shift+Q',
  confirm: 'CommandOrControl+Shift+Enter', // say yes to a click/typing Featherfall proposed
};

const DRAW_OPS = new Set(['point', 'tap', 'level', 'timers', 'circle', 'box', 'arrow', 'path', 'say', 'caption', 'answer', 'solid', 'text', 'board', 'board_step', 'board_close', 'model3d', 'model_cmd', 'model_close', 'erase', 'clear', 'status']);
const MODES = new Set(['idle', 'listening', 'thinking', 'acting']);

let overlay = null;
let bus = null;
let mode = 'idle';
let tray = null;
let paused = false;
let setup = null;                          // the window for the AI keys
let setupNews = [];                        // what it should hear once it's ready
const ICON = path.join(__dirname, 'assets', 'featherfall.ico');
const LINKS = { claude: 'https://platform.claude.com/settings/keys', groq: 'https://console.groq.com/keys', gemini: 'https://aistudio.google.com/apikey' };
const KEYS = ['ANTHROPIC_API_KEY', 'GROQ_API_KEY', 'GEMINI_API_KEY'];

if (!app.requestSingleInstanceLock()) app.quit();

ipcMain.on('grab', (e, on) => {
  if (overlay && !overlay.isDestroyed() && e.sender === overlay.webContents) {
    overlay.setIgnoreMouseEvents(on !== true, { forward: true });
  }
});

// Yes and No in the notch are the same as saying it. And where the notch is, so the brain can leave it out of the pictures it looks at.
ipcMain.on('press', (e, label) => {
  if (overlay && !overlay.isDestroyed() && e.sender === overlay.webContents) { overlay.setIgnoreMouseEvents(true, { forward: true }); bus?.broadcast({ event: 'press', text: String(label).slice(0, 40) }); }
});
ipcMain.on('place', (e, r) => {
  if (!overlay || overlay.isDestroyed() || e.sender !== overlay.webContents || !Array.isArray(r) || r.length !== 4 || !r.every(num)) return;
  const d = screen.getPrimaryDisplay(); const k = d.scaleFactor;
  const o = process.platform === 'win32' ? screen.dipToScreenPoint({ x: d.bounds.x, y: d.bounds.y }) : { x: d.bounds.x * k, y: d.bounds.y * k };
  bus?.broadcast({ event: 'notch', rect: r[2] ? [o.x + r[0] * k, o.y + r[1] * k, o.x + r[2] * k, o.y + r[3] * k].map(Math.round) : null });
});

ipcMain.on('seen', (e, r) => {              // the drawing checked itself: is it really visible?
  if (overlay && !overlay.isDestroyed() && e.sender === overlay.webContents) bus?.broadcast({ event: 'seen', share: Number(r?.share) || 0, parts: Number(r?.parts) || 0, hidden: Number(r?.hidden) || 0 });
});

// ---------- the AI keys ----------
// The keys only pass through: from this window over the local bus to the brain, which tests them and puts them into Windows' password store.
function openSetup(news) {
  if (news) setupNews.push(news);
  if (setup && !setup.isDestroyed()) { flushSetup(); setup.show(); setup.focus(); return; }
  setup = new BrowserWindow({
    width: 540, height: 660, useContentSize: true, resizable: false, maximizable: false, fullscreenable: false, autoHideMenuBar: true, show: false, title: 'Featherfall', icon: ICON, backgroundColor: '#100d16',
    webPreferences: { preload: path.join(__dirname, 'setup', 'preload.js'), contextIsolation: true, nodeIntegration: false, sandbox: true },
  });
  setup.removeMenu();
  setup.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  setup.webContents.on('will-navigate', (e) => e.preventDefault());
  setup.loadFile(path.join(__dirname, 'setup', 'index.html'));
  setup.once('ready-to-show', () => { setup.show(); flushSetup(); });
  setup.on('closed', () => { setup = null; setupNews = []; bus?.broadcast({ event: 'keys_later' }); });
}
function flushSetup() {
  if (!setup || setup.isDestroyed() || setup.webContents.isLoading()) return;
  for (const m of setupNews.splice(0)) setup.webContents.send('setup', m);
}
const fromSetup = (e) => setup && !setup.isDestroyed() && e.sender === setup.webContents;
ipcMain.on('setup-save', (e, keys) => {
  if (!fromSetup(e) || !keys || typeof keys !== 'object') return;
  bus?.broadcast({ event: 'keys', keys: Object.fromEntries(KEYS.filter((k) => typeof keys[k] === 'string').map((k) => [k, keys[k].slice(0, 400)])) });
});
ipcMain.on('setup-later', (e) => { if (fromSetup(e)) setup.close(); });
ipcMain.on('setup-link', (e, which) => { if (fromSetup(e) && Object.hasOwn(LINKS, which)) shell.openExternal(LINKS[which]); });

function setupCommand(cmd) {
  if (cmd.close) { if (setup && !setup.isDestroyed()) setup.close(); return; }
  const m = {};
  if (Array.isArray(cmd.have)) m.have = cmd.have.filter((k) => KEYS.includes(k));
  if (KEYS.includes(cmd.name)) Object.assign(m, { name: cmd.name, ok: cmd.ok === true, why: String(cmd.why || '').slice(0, 200) });
  if (cmd.finished) Object.assign(m, { finished: true, ok: cmd.ok === true });
  if (cmd.open) openSetup(m); else { setupNews.push(m); flushSetup(); }
}

// ---------- the icon next to the clock ----------
function trayMenu() {
  if (!tray) return;
  tray.setContextMenu(Menu.buildFromTemplate([
    { label: 'Say "Featherfall", then what you want', enabled: false },
    { type: 'separator' },
    { label: 'Pause listening', type: 'checkbox', checked: paused, click: (i) => { paused = i.checked; bus?.broadcast({ event: 'pause', on: paused }); } },
    { label: 'AI keys…', click: () => { bus?.broadcast({ event: 'keys_open' }); openSetup(); } },
    { label: 'Show the log', click: () => shell.openPath(path.join(__dirname, '..', 'brain', 'session.log')) },
    { type: 'separator' },
    { label: 'Quit Featherfall', click: () => app.quit() },
  ]));
}
function createTray() {
  try {
    tray = new Tray(nativeImage.createFromPath(ICON)); tray.setToolTip('Featherfall'); trayMenu();
    tray.on('click', () => tray.popUpContextMenu());
  } catch (err) { console.warn('[featherfall] no tray icon:', err.message); }
}

function createOverlay() {
  const d = screen.getPrimaryDisplay();
  const { x, y, width, height } = d.bounds;
  overlay = new BrowserWindow({
    x, y, width, height,
    transparent: true,
    backgroundColor: '#00000000',
    frame: false,
    resizable: false,
    movable: false,
    fullscreenable: false,
    skipTaskbar: true,
    focusable: false,      // never steals focus from the app you're using
    hasShadow: false,
    alwaysOnTop: true,
    show: false,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
    },
  });
  overlay.setAlwaysOnTop(true, 'screen-saver');
  overlay.setIgnoreMouseEvents(true, { forward: true }); // clicks pass straight through
  overlay.setVisibleOnAllWorkspaces(true);
  overlay.loadFile(path.join(__dirname, 'overlay', 'index.html'));
  overlay.once('ready-to-show', () => overlay.showInactive());
}

// Coordinates: the brain can send "dip" (Electron's logical pixels, default)
// or "physical" (real screen pixels, which is what Windows UI Automation reports).
// We convert to overlay-local logical pixels so the pointer lands on the right spot
// even with 125% / 150% display scaling.
function toOverlaySpace(cmd) {
  const d = screen.getPrimaryDisplay();
  const physical = cmd.space === 'physical';
  const conv = (x, y) => {
    let p = { x, y };
    if (physical) {
      p = process.platform === 'win32'
        ? screen.screenToDipPoint(p)
        : { x: x / d.scaleFactor, y: y / d.scaleFactor };
    }
    return { x: p.x - d.bounds.x, y: p.y - d.bounds.y };
  };
  const len = (v) => (physical ? v / d.scaleFactor : v);
  const out = { ...cmd };
  delete out.space;
  if (num(cmd.x) && num(cmd.y)) Object.assign(out, conv(cmd.x, cmd.y));
  if (num(cmd.x1) && num(cmd.y1) && num(cmd.x2) && num(cmd.y2)) {
    const a = conv(cmd.x1, cmd.y1);
    const b = conv(cmd.x2, cmd.y2);
    Object.assign(out, { x1: a.x, y1: a.y, x2: b.x, y2: b.y });
  }
  if (cmd.op === 'tap' && num(cmd.x2) && num(cmd.y2)) { const b = conv(cmd.x2, cmd.y2); Object.assign(out, { x2: b.x, y2: b.y }); }
  if (Array.isArray(cmd.points)) {
    out.points = cmd.points
      .filter((pt) => Array.isArray(pt) && num(pt[0]) && num(pt[1]))
      .slice(0, 2000)
      .map(([px, py]) => { const p = conv(px, py); return [p.x, p.y]; });
  }
  for (const k of ['w', 'h', 'r']) if (num(cmd[k])) out[k] = len(cmd[k]);
  return out;
}

function num(v) { return typeof v === 'number' && Number.isFinite(v); }

function validate(cmd) {
  if (!cmd || typeof cmd !== 'object') throw new Error('command must be an object');
  if (!DRAW_OPS.has(cmd.op)) throw new Error(`unknown op: ${cmd.op}`);
  if (cmd.text != null) cmd.text = String(cmd.text).slice(0, 500);
  if (cmd.label != null) cmd.label = String(cmd.label).slice(0, 120);
  if (cmd.sub != null) cmd.sub = String(cmd.sub).slice(0, 200);
  if (cmd.op === 'answer') cmd.text = String(cmd.text || '').slice(0, 1200);
  if (cmd.op === 'text') cmd.text = String(cmd.text || '').slice(0, 200);
  if (cmd.op === 'board') cmd.title = String(cmd.title || '').slice(0, 200);
  if (cmd.op === 'model3d') cmd.parts = (Array.isArray(cmd.parts) ? cmd.parts : []).filter((p) => p && typeof p === 'object').slice(0, 200);
  if (cmd.op === 'board_step') {
    if (cmd.svg != null) cmd.svg = String(cmd.svg).slice(0, 160000);
    if (cmd.say != null) cmd.say = String(cmd.say).slice(0, 600);
    if (cmd.hint != null) cmd.hint = String(cmd.hint).slice(0, 120);
  }
  if (cmd.ids != null) cmd.ids = (Array.isArray(cmd.ids) ? cmd.ids : []).map(String).slice(0, 100);
  if (cmd.id != null) cmd.id = String(cmd.id).slice(0, 64);
  if (cmd.op === 'timers') cmd.rows = (Array.isArray(cmd.rows) ? cmd.rows : []).slice(0, 6).map((r) => ({ label: String(r?.label || '').slice(0, 40), end: Number(r?.end) || 0 }));
  if (cmd.op === 'level') return { op: 'level', v: Math.max(0, Math.min(1, Number(cmd.v) || 0)) };
  if (cmd.buttons != null) cmd.buttons = (Array.isArray(cmd.buttons) ? cmd.buttons : []).slice(0, 3).map((b) => String(b).slice(0, 24));
  cmd.tentative = Boolean(cmd.tentative);
  if (cmd.op === 'status' && !MODES.has(cmd.mode)) throw new Error(`unknown mode: ${cmd.mode}`);
  return cmd;
}

function send(cmd) {
  const c = validate(cmd);
  if (c.op === 'status') mode = c.mode;
  if (overlay && !overlay.isDestroyed()) overlay.webContents.send('cmd', toOverlaySpace(c));
}

function stopEverything() {
  send({ op: 'clear' });
  send({ op: 'status', mode: 'idle', text: 'Stopped' });
  bus?.broadcast({ event: 'stop' });
}

function runDemo() {
  const { width, height } = screen.getPrimaryDisplay().workAreaSize;
  const cx = Math.round(width / 2);
  const cy = Math.round(height / 2);
  const steps = [
    { op: 'clear' },
    { op: 'status', mode: 'acting', text: 'Demo' },
    { op: 'say', text: "Hi, I'm Featherfall. Let me show you around." },
    { op: 'point', x: 60, y: 30, label: 'Up here: menus usually live at the top', ttl: 4000 },
    { op: 'circle', x: width - 60, y: height - 50, r: 36, ttl: 4000 },
    { op: 'point', x: width - 60, y: height - 50, label: 'Your clock and tray are here', ttl: 4000 },
    { op: 'box', x: cx - 220, y: cy - 90, w: 440, h: 180, ttl: 5000 },
    { op: 'arrow', x1: cx - 380, y1: cy + 220, x2: cx - 230, y2: cy + 95, ttl: 5000 },
    { op: 'say', text: 'I can box things, draw arrows, circle buttons, and erase on my own.' },
    { op: 'status', mode: 'idle', text: 'Ready' },
  ];
  steps.forEach((s) => send(s));
}

app.whenReady().then(async () => {
  createOverlay();
  createTray();

  bus = await startBus({
    userDataDir: app.getPath('userData'),
    onMessage: async (msg) => {
      if (msg.op === 'ping') return;
      const { req, ...cmd } = msg;
      if (cmd.op === 'setup') { setupCommand(cmd); return; }
      if (cmd.op === 'quit') { app.quit(); return; }       // a newer copy takes over
      if (cmd.op === 'paused') { paused = cmd.on === true; trayMenu(); return; }
      send(cmd);
    },
  });
  console.log(`[featherfall] bus on 127.0.0.1:${bus.port} (token in ${bus.file})`);

  const ok = [
    globalShortcut.register(HOTKEYS.talk, () => {
      const next = mode === 'listening' ? 'idle' : 'listening';
      send({ op: 'status', mode: next, text: next === 'listening' ? 'Listening…' : 'Ready' });
      bus.broadcast({ event: 'hotkey', name: 'talk', mode: next });
    }),
    globalShortcut.register(HOTKEYS.stop, stopEverything),
    globalShortcut.register(HOTKEYS.confirm, () => bus.broadcast({ event: 'hotkey', name: 'confirm' })),
    globalShortcut.register(HOTKEYS.demo, runDemo),
    globalShortcut.register(HOTKEYS.quit, () => app.quit()),
  ];
  if (ok.includes(false)) console.warn('[featherfall] a hotkey is already used by another app');

  overlay.webContents.once('did-finish-load', () => {
    send({ op: 'status', mode: 'idle', text: 'Ready' });
    if (process.argv.includes('--demo')) setTimeout(runDemo, 400);
  });
});

app.on('window-all-closed', () => {});      // closing the key window doesn't end Featherfall

app.on('will-quit', () => {
  globalShortcut.unregisterAll();
  bus?.close();
});
