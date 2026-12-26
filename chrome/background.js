// Featherfall for Chrome: a small bridge between the page you're on and Featherfall on this PC.
// It connects only to 127.0.0.1 (your own computer) with a secret from pair.json, which Featherfall writes at every start.
// It never reads banks, payment pages, password managers or sign-in pages, and never touches password or card boxes.
let ws = null;
let trying = false;

const PRIVATE_HOST = /(^|[.-])(bank\w*|\w*bank|paypal|stripe|venmo|cashapp|zellepay|wise|revolut|coinbase|binance|kraken|robinhood|fidelity|schwab|vanguard|chase|wellsfargo|capitalone|americanexpress|discover|citi|citibank|1password|bitwarden|lastpass|dashlane|keepersecurity|nordpass|plaid|turbotax|irs|ssa|uscis)\.(com|net|org|io|app|gov|co\.uk|eu|me|us)$/i;
const PRIVATE_SITE = /^(accounts\.google\.com|passwords\.google\.com|pay\.google\.com|myaccount\.google\.com|login\.microsoftonline\.com|login\.live\.com|account\.microsoft\.com|appleid\.apple\.com|account\.apple\.com|console\.anthropic\.com|platform\.claude\.com|platform\.openai\.com|console\.groq\.com|aistudio\.google\.com)$/i;
const PRIVATE_PATH = /\/(checkout|payments?|billing|wallet|api[-_]?keys?|passwords?|2fa|mfa)(\/|\?|$)/i;

async function blocked(url) {
  let u;
  try { u = new URL(url); } catch { return 'no page'; }
  if (!/^https?:$/.test(u.protocol)) return 'a page of Chrome itself';
  if (PRIVATE_HOST.test(u.hostname) || PRIVATE_SITE.test(u.hostname) || PRIVATE_PATH.test(u.pathname + u.search)) return 'a private page';
  const { off = [] } = await chrome.storage.local.get('off');
  return off.includes(u.hostname) ? 'turned off on this site' : '';
}

async function front() {
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  if (!tab) throw new Error('no page is open');
  return tab;
}

const row = (t) => ({ id: t.id, title: (t.title || '').slice(0, 90), host: hostOf(t.url), active: t.active, pinned: t.pinned, sound: !!t.audible, muted: !!(t.mutedInfo && t.mutedInfo.muted), window: t.windowId });
function hostOf(url) { try { return new URL(url).hostname.replace(/^www\./, ''); } catch { return ''; } }
const settle = (id, ms = 8000) => new Promise((done) => {
  const end = () => { chrome.tabs.onUpdated.removeListener(look); clearTimeout(t); done(); };
  const look = (i, c) => { if (i === id && c.status === 'complete') end(); };
  const t = setTimeout(end, ms); chrome.tabs.onUpdated.addListener(look);
});

async function inPage(tab, cmd, frameId) {
  const why = await blocked(tab.url);
  if (why) throw new Error(why);
  const target = frameId === undefined ? { tabId: tab.id, allFrames: !!cmd.frames } : { tabId: tab.id, frameIds: [frameId] };
  const call = () => chrome.scripting.executeScript({ target, func: (c) => (window.__featherfall ? window.__featherfall(c) : { missing: true }), args: [cmd] });
  let out = await call();
  if (out.some((r) => r.result && r.result.missing)) {
    await chrome.scripting.executeScript({ target, files: ['page.js'] });
    out = await call();
  }
  return out;
}

async function one(tab, cmd, frameId) {
  const [r] = await inPage(tab, cmd, frameId);
  const v = r && r.result;
  if (!v) throw new Error('the page did not answer');
  if (v.error) throw new Error(v.error);
  return v;
}

const TABS = {
  async list() { return { tabs: (await chrome.tabs.query({})).map(row) }; },
  async go({ to }) { const t = await chrome.tabs.update(to, { active: true }); chrome.windows.update(t.windowId, { focused: true }).catch(() => {}); return { tab: row(t) }; },
  async open({ url, background }) { if (!/^https?:\/\//i.test(url)) throw new Error('only web addresses'); const t = await chrome.tabs.create({ url, active: !background }); if (!background) await settle(t.id); return { tab: row(await chrome.tabs.get(t.id)) }; },
  async visit({ url }) { if (!/^https?:\/\//i.test(url)) throw new Error('only web addresses'); const t = await front(); const w = settle(t.id); await chrome.tabs.update(t.id, { url }); await w; return { tab: row(await chrome.tabs.get(t.id)) }; },
  async close({ ids }) { await chrome.tabs.remove(ids); return { n: ids.length }; },
  async back() { const t = await front(); const w = settle(t.id, 3000); await chrome.tabs.goBack(t.id); await w; return {}; },
  async forward() { const t = await front(); const w = settle(t.id, 3000); await chrome.tabs.goForward(t.id); await w; return {}; },
  async reload() { const t = await front(); const w = settle(t.id); await chrome.tabs.reload(t.id); await w; return {}; },
  async copy() { return { tab: row(await chrome.tabs.duplicate((await front()).id)) }; },
  async pin({ on }) { const t = await front(); await chrome.tabs.update(t.id, { pinned: on !== false }); return {}; },
  async mute({ ids, on }) { for (const i of ids) await chrome.tabs.update(i, { muted: on !== false }); return { n: ids.length }; },
  async group({ ids, name }) { const g = await chrome.tabs.group({ tabIds: ids }); if (name) await chrome.tabGroups.update(g, { title: String(name).slice(0, 40) }); return { n: ids.length }; },
  async zoom({ percent, by }) { const t = await front(); const z = percent ? percent / 100 : (await chrome.tabs.getZoom(t.id)) + (by || 0) / 100; await chrome.tabs.setZoom(t.id, Math.min(5, Math.max(.25, z))); return { percent: Math.round(100 * (await chrome.tabs.getZoom(t.id))) }; },
};

async function work(q) {
  if (q.do === 'ping') return {};
  if (q.do.startsWith('tab_')) { const f = TABS[q.do.slice(4)]; if (!f) throw new Error('unknown'); return f(q); }
  const tab = q.tab ? await chrome.tabs.get(q.tab) : await front();
  if (q.do === 'where') return { host: hostOf(tab.url || tab.pendingUrl), next: hostOf(tab.pendingUrl), ready: /^https?:/.test(tab.url || '') && !(tab.pendingUrl && tab.pendingUrl !== tab.url), loading: tab.status === 'loading', title: tab.title || '' };
  if (q.do === 'info') {
    const why = await blocked(tab.url);
    if (why) return { private: why, title: tab.title, tab: tab.id };
    return { ...(await one(tab, { do: 'info' })), tab: tab.id, url: tab.url, title: tab.title, loading: tab.status !== 'complete' };
  }
  if (q.do === 'elements') {
    const why = await blocked(tab.url);
    if (why) return { private: why, title: tab.title, tab: tab.id };
    const all = await inPage(tab, { do: 'elements', frames: true });
    const main = all.find((r) => r.frameId === 0);
    if (!main || !main.result) throw new Error('the page did not answer');
    if (all.some((r) => r.result && r.result.card)) return { private: 'a payment page', title: tab.title, tab: tab.id };
    const els = [];
    for (const r of all) if (r.result && r.result.els) for (const e of r.result.els) els.push(r.frameId ? { ...e, frame: r.frameId, seen: false } : e);      // inside a frame the place on screen isn't known
    return { ...main.result, els: els.slice(0, 420), tab: tab.id, title: tab.title, loading: tab.status !== 'complete' };
  }
  let got;
  try { got = await one(tab, q, q.frame); } catch (e) {
    // the click opened another page before this one could answer: that's a success
    if (!/^(click|enter|type)$/.test(q.do) || !/did not answer|removed|closed|Frame/i.test(String(e.message))) throw e;
    got = { leaves: true, changed: true };
  }
  if (got.open) { const t = await chrome.tabs.create({ url: got.open, openerTabId: tab.id }); await settle(t.id, 6000); return { ...got, title: (await chrome.tabs.get(t.id)).title }; }
  if (got.leaves) {
    for (let i = 0; i < 16 && (await chrome.tabs.get(tab.id)).status === 'complete' && (await chrome.tabs.get(tab.id)).url === tab.url; i++) await new Promise((r) => setTimeout(r, 50));
    if ((await chrome.tabs.get(tab.id)).status !== 'complete') await settle(tab.id, 5000);
  }
  return { ...got, title: (await chrome.tabs.get(tab.id)).title };
}

// Newer files in the folder (you updated Featherfall)? Then it loads them itself: nobody has to press "reload" in chrome://extensions.
async function stamp() {
  let h = 7;
  for (const f of ['manifest.json', 'background.js', 'page.js', 'popup.html', 'popup.js', 'popup.css']) { const t = await (await fetch(chrome.runtime.getURL(f), { cache: 'no-store' })).text(); for (let i = 0; i < t.length; i++) h = (h * 31 + t.charCodeAt(i)) | 0; }
  return String(h);
}
async function newer() {
  const [{ stamp: was }, now] = [await chrome.storage.local.get('stamp'), await stamp()];
  if (was === now) return false;
  await chrome.storage.local.set({ stamp: now });          // first, so it can never go round in circles
  return !!was;
}

async function connect() {
  if (trying || (ws && ws.readyState <= 1)) return;
  trying = true;
  try {
    if (await newer()) { chrome.runtime.reload(); return; }
    const r = await fetch(chrome.runtime.getURL('pair.json') + '?' + Date.now(), { cache: 'no-store' });
    const { port, token } = await r.json();
    ws = new WebSocket(`ws://127.0.0.1:${Number(port)}/?token=${encodeURIComponent(token)}`);
    ws.onmessage = async (m) => {
      const q = JSON.parse(m.data);
      let out;
      try { out = { ok: true, ...(await work(q)) }; } catch (e) { out = { ok: false, why: String((e && e.message) || e).slice(0, 200) }; }
      if (ws && ws.readyState === 1) ws.send(JSON.stringify({ id: q.id, ...out }));
    };
    ws.onopen = () => chrome.action.setBadgeText({ text: '' });
    ws.onclose = () => { ws = null; };
    ws.onerror = () => {};
  } catch { ws = null; }                    // Featherfall isn't running: try again later
  trying = false;
}

chrome.alarms.create('featherfall', { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(connect);
chrome.runtime.onStartup.addListener(connect);
chrome.runtime.onInstalled.addListener(async () => { try { await chrome.storage.local.set({ stamp: await stamp() }); } catch { /* next time */ } connect(); });
chrome.tabs.onActivated.addListener(connect);
chrome.tabs.onUpdated.addListener((_id, c) => { if (c.status === 'complete') connect(); });
chrome.windows.onFocusChanged.addListener(connect);
chrome.runtime.onMessage.addListener((m, _from, reply) => {
  if (m === 'state') { connect().then(() => setTimeout(() => reply({ on: !!ws && ws.readyState === 1 }), 250)); return true; }
  return false;
});
connect();
