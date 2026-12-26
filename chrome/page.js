// Runs inside the page, but in Chrome's separate world: the site can't see or change it.
// Reads the real buttons, links and boxes, and uses them when Featherfall asks. Password, card and code boxes are never read or filled.
(() => {
  if (window.__featherfall) return;
  const gen = Math.random().toString(36).slice(2, 8);
  const ids = new Map(); const nums = new WeakMap(); let last = 0;
  const flat = (s) => String(s || '').replace(/[\u200b-\u200f\u202a-\u202e]/g, '').replace(/\s+/g, ' ').trim();
  const WANT = 'a[href],button,input,select,textarea,summary,[role=button],[role=link],[role=tab],[role=menuitem],[role=menuitemradio],[role=menuitemcheckbox],[role=checkbox],[role=radio],[role=switch],[role=option],[role=combobox],[role=textbox],[role=searchbox],[role=slider],[role=treeitem],[contenteditable=""],[contenteditable=true],video';
  const SECRET = /pass(word|code)?|cvv|cvc|card.?num|cardnumber|iban|ssn|social.?security|one.?time|otp|pin\b|routing|account.?num/i;

  function* deep(root, sel) {
    for (const e of root.querySelectorAll('*')) {
      if (e.matches(sel)) yield e;
      if (e.shadowRoot) yield* deep(e.shadowRoot, sel);
    }
  }
  const shown = (e) => {
    if (e.checkVisibility && !e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return null;
    const r = e.getBoundingClientRect();
    return r.width > 3 && r.height > 3 ? r : null;
  };
  const secret = (e) => {
    if (!/^(INPUT|TEXTAREA)$/.test(e.tagName)) return false;
    const a = (e.autocomplete || '').toLowerCase();
    return e.type === 'password' || a.startsWith('cc-') || a === 'one-time-code' || /password/.test(a) || SECRET.test(`${e.name} ${e.id}`) || SECRET.test(e.getAttribute('aria-label') || '') || SECRET.test(e.placeholder || '');
  };
  const isCard = (e) => (e.autocomplete || '').toLowerCase().startsWith('cc-') || /card.?num|cardnumber|cvv|cvc/i.test(`${e.name} ${e.id}`);
  const byIds = (e, a) => flat((e.getAttribute(a) || '').split(/\s+/).map((i) => { const x = i && e.getRootNode().getElementById && e.getRootNode().getElementById(i); return x ? x.textContent : ''; }).join(' '));
  // the words of a label that wraps its own box, without the box's choices
  const wordsAround = (l, e) => { let t = ''; const w = document.createTreeWalker(l, NodeFilter.SHOW_TEXT); let n; while ((n = w.nextNode())) if (!e.contains(n) && !/^(SCRIPT|STYLE)$/.test(n.parentElement.tagName)) t += ` ${n.data}`; return t; };
  function nameOf(e) {
    let n = byIds(e, 'aria-labelledby') || flat(e.getAttribute('aria-label'));
    if (!n && e.labels && e.labels.length) n = flat([...e.labels].map((l) => (l.contains(e) ? wordsAround(l, e) : l.innerText)).join(' '));
    if (!n && /^(INPUT)$/.test(e.tagName) && /^(submit|button|reset)$/.test(e.type)) n = flat(e.value) || (e.type === 'submit' ? 'Submit' : '');
    if (!n && !/^(INPUT|TEXTAREA|SELECT|VIDEO)$/.test(e.tagName) && !e.isContentEditable) n = flat(e.innerText);
    if (!n) n = flat(e.placeholder || e.getAttribute('aria-placeholder') || e.getAttribute('data-placeholder') || e.title);
    if (!n) { const i = e.querySelector('img[alt],svg title,[aria-label],[title]'); if (i) n = flat(i.alt || i.getAttribute('aria-label') || i.getAttribute('title') || i.textContent); }
    if (!n && e.name) n = flat(e.name.replace(/[_\-[\]]+/g, ' '));
    if (!n && e.tagName === 'A') { try { n = flat(decodeURIComponent(new URL(e.href).pathname.split('/').filter(Boolean).pop() || '').replace(/[-_]+/g, ' ')); } catch { /* odd link */ } }
    if (!n && e.tagName === 'VIDEO') n = 'video';
    return n.slice(0, 140);
  }
  function kindOf(e) {
    const r = (e.getAttribute('role') || '').toLowerCase();
    const R = { button: 'button', link: 'link', tab: 'tab', menuitem: 'menuitem', menuitemradio: 'menuitem', menuitemcheckbox: 'menuitem', checkbox: 'checkbox', switch: 'checkbox', radio: 'radio', option: 'listitem', treeitem: 'treeitem', slider: 'slider', textbox: 'textbox', searchbox: 'textbox' };
    if (e.tagName === 'INPUT') { const T = { checkbox: 'checkbox', radio: 'radio', range: 'slider', submit: 'button', button: 'button', reset: 'button', image: 'button', file: 'button', number: 'number' }; return T[e.type] || (r === 'combobox' ? 'textbox' : 'textbox'); }
    if (e.tagName === 'TEXTAREA' || e.isContentEditable) return 'textbox';
    if (e.tagName === 'SELECT') return 'dropdown';
    if (r === 'combobox') return 'dropdown';
    if (R[r]) return R[r];
    return { A: 'link', BUTTON: 'button', SUMMARY: 'button', VIDEO: 'item' }[e.tagName] || 'button';
  }
  function stateOf(e, kind) {
    const s = [];
    if (e.disabled || e.getAttribute('aria-disabled') === 'true') s.push('disabled');
    if (kind === 'checkbox' || kind === 'radio') { const on = e.checked !== undefined && e.tagName === 'INPUT' ? e.checked : e.getAttribute('aria-checked') === 'true'; s.push(on ? 'on' : 'off'); }
    if (e.getAttribute('aria-selected') === 'true' || (e.getAttribute('aria-current') && e.getAttribute('aria-current') !== 'false')) s.push('selected');
    if (e.getAttribute('aria-pressed') === 'true') s.push('on');
    if (e.getAttribute('aria-expanded') === 'true' || (e.tagName === 'SUMMARY' && e.parentElement.open)) s.push('open');
    if (e.required && !e.value) s.push('must be filled');
    if (e === document.activeElement) s.push('cursor here');
    return s.join(' ');
  }
  const valueOf = (e) => (secret(e) ? '' : e.tagName === 'SELECT' ? flat([...e.selectedOptions].map((o) => o.text).join(', ')) : e.isContentEditable ? flat(e.innerText) : /^(INPUT|TEXTAREA)$/.test(e.tagName) && !/^(submit|button|checkbox|radio|file|image|hidden)$/.test(e.type) ? flat(e.value) : '').slice(0, 300);
  const idOf = (e) => { if (!nums.has(e)) { nums.set(e, ++last); ids.set(last, new WeakRef(e)); } return `${gen}:${nums.get(e)}`; };
  function get(id) {
    const [g, n] = String(id).split(':'); const ref = g === gen && ids.get(Number(n)); const e = ref && ref.deref();
    if (!e || !e.isConnected) throw new Error('that is not on the page any more');
    return e;
  }
  function elements() {
    const els = []; let card = false; const W = innerWidth; const H = innerHeight;
    for (const e of deep(document, WANT)) {
      if (e.tagName === 'INPUT' && e.type === 'hidden') continue;
      if (e.parentElement && e.parentElement.closest('a[href],button') && !/^(INPUT|SELECT|TEXTAREA|BUTTON|A)$/.test(e.tagName)) continue;
      const r = shown(e); if (!r) continue;
      if (e.tagName === 'INPUT' && isCard(e)) card = true;
      const kind = kindOf(e); const name = nameOf(e); const pw = secret(e);
      if (!name && kind !== 'textbox') continue;
      const seen = r.bottom > 0 && r.right > 0 && r.top < H && r.left < W;
      let under = false;
      if (seen && els.length < 260) { const x = Math.min(W - 1, Math.max(0, r.left + r.width / 2)); const y = Math.min(H - 1, Math.max(0, r.top + r.height / 2)); const t = document.elementFromPoint(x, y); under = !!t && t !== e && !e.contains(t) && !t.contains(e) && !(t.shadowRoot) && !(t.closest('label') && e.labels && [...e.labels].includes(t.closest('label'))); }
      if (under) continue;                                   // a box or banner covers it
      els.push({ id: idOf(e), kind, name: name || '(empty)', value: valueOf(e), state: stateOf(e, kind), pw, seen, r: [r.left, r.top, r.right, r.bottom].map(Math.round), multi: e.tagName === 'TEXTAREA' || e.isContentEditable || undefined, opts: e.tagName === 'SELECT' ? [...e.options].slice(0, 14).map((o) => flat(o.text).slice(0, 40)) : undefined });
      if (els.length >= 900) break;
    }
    els.sort((a, b) => b.seen - a.seen);
    return { card, els: els.slice(0, 400), w: W, h: H, y: Math.round(scrollY), more: document.documentElement.scrollHeight - scrollY - H > 40 };
  }
  // Did anything on the page react? Watched for a moment, so "clicked" is never only a guess.
  const reacts = (act, ms = 700) => new Promise((done) => {
    let hit = false; const url = location.href; const focus = document.activeElement; const top = scrollY;
    const o = new MutationObserver((m) => { if (m.some((x) => x.type !== 'attributes' || !/^(style)$/.test(x.attributeName))) hit = true; });
    o.observe(document, { childList: true, subtree: true, attributes: true, characterData: true });
    let out; try { out = act(); } catch (e) { o.disconnect(); throw e; }
    const end = Date.now() + ms;
    const look = () => { if (hit || location.href !== url || document.activeElement !== focus || scrollY !== top || Date.now() > end) { o.disconnect(); setTimeout(() => done({ ...out, changed: hit || location.href !== url || document.activeElement !== focus }), 60); } else setTimeout(look, 40); };
    setTimeout(look, 40);
  });
  function press(e, type = 'click') {
    e.scrollIntoView({ block: 'center', inline: 'nearest' });
    const r = e.getBoundingClientRect(); const o = { bubbles: true, cancelable: true, composed: true, view: window, clientX: r.left + r.width / 2, clientY: r.top + r.height / 2, button: 0 };
    e.dispatchEvent(new PointerEvent('pointerover', o)); e.dispatchEvent(new MouseEvent('mouseover', o));
    e.dispatchEvent(new PointerEvent('pointerdown', { ...o, buttons: 1, pointerId: 1, isPrimary: true })); e.dispatchEvent(new MouseEvent('mousedown', { ...o, buttons: 1 }));
    if (e.focus) e.focus({ preventScroll: true });
    e.dispatchEvent(new PointerEvent('pointerup', { ...o, pointerId: 1, isPrimary: true })); e.dispatchEvent(new MouseEvent('mouseup', o));
    if (e.click) e.click(); else e.dispatchEvent(new MouseEvent('click', o));
    if (type === 'double') e.dispatchEvent(new MouseEvent('dblclick', o));
  }
  function setText(e, text) {
    const proto = e.tagName === 'TEXTAREA' ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype;
    Object.getOwnPropertyDescriptor(proto, 'value').set.call(e, text);
    e.dispatchEvent(new InputEvent('input', { bubbles: true, composed: true, data: text, inputType: 'insertText' })); e.dispatchEvent(new Event('change', { bubbles: true }));
  }
  function enter(e) {
    const o = { key: 'Enter', code: 'Enter', keyCode: 13, which: 13, bubbles: true, cancelable: true, composed: true };
    const go = e.dispatchEvent(new KeyboardEvent('keydown', o)); e.dispatchEvent(new KeyboardEvent('keypress', o)); e.dispatchEvent(new KeyboardEvent('keyup', o));
    if (go && e.form && e.tagName === 'INPUT') { if (e.form.requestSubmit) e.form.requestSubmit(); else e.form.submit(); }
  }
  const sameWords = (a, b) => flat(a).toLowerCase() === flat(b).toLowerCase();
  function main() {
    let best = null; let most = 0;
    for (const e of document.querySelectorAll('article,main,[role=main],#content,.post,.article')) { const n = (e.innerText || '').length; if (n > most) { most = n; best = e; } }
    return most > 500 || most > (document.body.innerText || '').length * 0.4 ? best : document.body;
  }
  // ---- "the third one": every repeated thing of a page (videos, products, articles, results), in the order you read it ----
  const HEAD = 'h1,h2,h3,h4,h5,[role=heading]';
  const SIDE = 'nav,header,footer,aside,[role=navigation],[role=banner],[role=contentinfo],[role=complementary],dialog,[role=dialog]';
  const ADS = '#tads,#tadsb,[data-text-ad],ytd-ad-slot-renderer,ytd-in-feed-ad-layout-renderer,ytd-promoted-sparkles-web-renderer,ytd-display-ad-renderer,[class*="sponsored" i],[id*="google_ads" i]';
  const AD = /^(ad|ads|sponsored|promoted|advertisement|anzeige|gesponsert)$/i;
  const up = (e) => e.parentElement || (e.getRootNode() instanceof ShadowRoot ? e.getRootNode().host : null);
  const near = (e, sel) => { for (let p = e; p; p = up(p)) if (p.matches(sel)) return p; return null; };
  const inYouTube = () => /(^|\.)youtube\.com$/.test(location.hostname);
  const videoId = (u) => { try { const x = new URL(u); return x.searchParams.get('v') || (x.pathname.match(/^\/shorts\/([\w-]+)/) || [])[1] || ''; } catch { return ''; } };

  // The rows of the list you mean (e-mails, chats, files), not the table a toolbar or some tabs are built with:
  // rows that share a list or look the same are one family, and the family that fills most of the page wins.
  const ROW = 'tr,[role=row],[role=option],[role=listitem]';
  function rowsOf() {
    let all = [...deep(document, ROW)].filter((e) => shown(e) && flat(e.innerText) && !e.matches('[role=tablist]') && !e.querySelector('th,[role=columnheader]') && !near(e, 'nav,[role=navigation],[role=menu],[role=menubar],[role=toolbar]'));
    const set = new Set(all); const kids = new Map(); const over = (e) => { for (let p = up(e); p; p = up(p)) if (set.has(p)) return p; return null; };
    for (const e of all) { const p = over(e); if (p) kids.set(p, (kids.get(p) || 0) + 1); }
    all = all.filter((e) => { const p = over(e); return !(kids.get(e) > 1) && !(p && kids.get(p) === 1); });          // a row inside a row counts once, a box around many rows is none
    const fam = []; const at = new Map();
    for (const e of all) {
      const list = near(up(e) || e, 'table,[role=grid],[role=table],[role=treegrid],[role=listbox],[role=list],ul,ol') || up(e);
      const looks = `${e.tagName}.${e.getAttribute('role') || ''}.${(e.getAttribute('class') || '').split(/\s+/)[0]}`;
      let f = at.get(list) || at.get(looks); if (!f) fam.push(f = { rows: [] });
      const g = at.get(looks); if (g && g !== f && g.rows.length) { f.rows.push(...g.rows); g.rows = []; for (const [k, v] of at) if (v === g) at.set(k, f); }
      f.rows.push(e); at.set(list, f); at.set(looks, f);
    }
    const size = (f) => f.rows.reduce((n, e) => { const r = e.getBoundingClientRect(); return n + Math.min(90000, r.width * r.height); }, 0);
    return (fam.sort((a, b) => size(b) - size(a))[0] || { rows: [] }).rows;
  }

  function found(kind) {
    const by = new Map(); const add = (key, o) => { const old = by.get(key); if (!old || (o.head - old.head || o.title.length - old.title.length) > 0) by.set(key, o); };
    if (/^(picture|photo|image|button|box|checkbox|row|tab)$/.test(kind)) {
      const sel = { button: 'button,[role=button],input[type=submit],input[type=button]', box: 'textarea,[role=textbox],[role=searchbox],[contenteditable=true],input:not([type=hidden]):not([type=submit]):not([type=button]):not([type=checkbox]):not([type=radio])', checkbox: 'input[type=checkbox],[role=checkbox],[role=switch]', row: 'row', tab: '[role=tab]' }[kind] || 'img';
      let i = 0;
      for (const e of kind === 'row' ? rowsOf() : deep(document, sel)) {
        const r = shown(e); if (!r || (sel === 'img' && (r.width < 90 || r.height < 70 || near(e, SIDE)))) continue;
        const a = sel === 'img' ? e.closest('a[href],button,[role=button]') || e : e;
        add(sel === 'img' ? (a.href || e.currentSrc || i) : i, { a, title: (flat(e.alt) || nameOf(a) || flat(e.innerText)).slice(0, 140), url: a.href || '', head: 0 }); i++;
      }
      return [...by.values()];
    }
    if (inYouTube()) {
      const short = kind === 'short'; const here = videoId(location.href);
      for (const a of deep(document, short ? 'a[href*="/shorts/"]' : 'a[href*="/watch?"]')) {
        const v = videoId(a.href); if (!v || v === here || !shown(a) || near(a, ADS) || near(a, 'nav,header,[role=navigation],ytd-guide-renderer,ytd-mini-guide-renderer,ytd-comments,#description,#movie_player,#masthead-container')) continue;
        const t = flat(a.title || a.getAttribute('aria-label') || a.innerText);
        if (t.length < 3 || /^[\d:.,\s]+$/.test(t) || /^(play all|now playing|mix|watch later|add to queue)$/i.test(t)) continue;       // "10:31" is only the length on the picture
        add(v, { a, title: flat(a.title || a.innerText || t).slice(0, 140), url: a.href.slice(0, 300), head: near(a, HEAD) || /title/.test(a.id + a.className) ? 1 : 0 });
      }
      return [...by.values()];
    }
    const all = [];
    for (const a of deep(document, 'a[href]')) {
      if (!/^https?:/.test(a.href) || !shown(a) || near(a, SIDE) || near(a, ADS)) continue;
      const h = a.querySelector(HEAD) || a.closest(HEAD); const t = flat(a.title || (a.querySelector(HEAD) || a).innerText) || flat((a.querySelector('img[alt]') || {}).alt);
      if (t.length < 3) continue;
      all.push({ a, title: t.slice(0, 140), url: a.href.slice(0, 300), head: h ? 1 : 0, key: a.href.split('#')[0] });
    }
    const heads = all.filter((x) => x.head); const count = new Set(heads.map((x) => x.key)).size;
    if (count >= 3 || (count && all.length < 12)) { for (const x of heads) add(x.key, x); return [...by.values()]; }
    // no headings: the biggest group of links that are built the same way
    const sig = (a) => { let s = ''; for (let e = a, i = 0; e && i < 5; e = up(e), i++) s += `${e.tagName}.${(e.getAttribute('class') || '').split(/\s+/).filter((x) => x && !/\d{3,}|active|selected|first|last|visited|current/i.test(x)).slice(0, 2).join('.')}/`; return s; };
    const groups = new Map();
    for (const x of all) { const k = sig(x.a); if (!groups.has(k)) groups.set(k, []); groups.get(k).push(x); }
    let best = []; let most = 0;
    for (const g of groups.values()) {
      if (g.length < 3) continue;
      const score = g.reduce((n, x) => { const r = x.a.getBoundingClientRect(); return n + Math.min(60000, r.width * r.height) + Math.min(40, x.title.length) * 150; }, 0);
      if (score > most) { most = score; best = g; }
    }
    for (const x of best.length ? best : all.filter((y) => y.title.split(' ').length >= 3)) {      // a picture and a title often lead to the same page: the words count
      const same = all.filter((y) => y.key === x.key).map((y) => [flat(y.a.innerText).length > 2 ? 1 : 0, y.title.length, y]).sort((p, q) => q[0] - p[0] || q[1] - p[1])[0][2];
      add(x.key, same);
    }
    return [...by.values()];
  }
  function items(kind = '') {
    const list = found(kind); const n = new Map();
    for (const x of list) for (let p = x.a; p; p = up(p)) n.set(p, (n.get(p) || 0) + 1);
    const out = [];
    for (const x of list) {                                  // the card = the biggest box that holds only this one
      let c = x.a; for (let p = c; p && n.get(p) === 1 && p !== document.body; p = up(p)) c = p;
      let r = c.getBoundingClientRect(); if (r.height > innerHeight * 1.6 || r.width < 4 || list.length < 2) r = x.a.getBoundingClientRect();
      if ((!kind || kind === 'row') && [...c.querySelectorAll('span,small,b,i,div,p')].slice(0, 160).some((e) => !e.childElementCount && AD.test(flat(e.textContent)))) continue;
      out.push({ ...x, l: r.left, t: r.top + scrollY, w: r.width, h: r.height });
    }
    const rows = [];
    for (const x of out.sort((a, b) => a.t - b.t)) {
      const row = rows.slice(-6).find((q) => x.t < q.t + Math.min(q.h, x.h) * 0.5 && q.all.every((y) => x.l >= y.l + y.w - 6 || x.l + x.w <= y.l + 6));
      if (row) row.all.push(x); else rows.push({ t: x.t, h: x.h, all: [x] });
    }
    return rows.flatMap((q) => q.all.sort((a, b) => a.l - b.l));
  }
  const results = () => items().slice(0, 40).map((x) => ({ id: idOf(x.a), title: x.title, url: x.url }));
  const wait = (ms) => new Promise((done) => setTimeout(done, ms));
  function roller() {
    const box = [...document.querySelectorAll('main,[role=main],div,ul,section')].filter((e) => e.scrollHeight > e.clientHeight + 80 && e.clientHeight > innerHeight * 0.5 && e.clientWidth > innerWidth * 0.35 && /(auto|scroll)/.test(getComputedStyle(e).overflowY)).sort((a, b) => b.clientHeight * b.clientWidth - a.clientHeight * a.clientWidth)[0];
    return document.documentElement.scrollHeight > innerHeight + 40 || !box ? { by: (d) => window.scrollBy({ top: d }), to: (y) => window.scrollTo({ top: y }), y: () => scrollY, all: () => document.documentElement.scrollHeight } : { by: (d) => box.scrollBy({ top: d }), to: (y) => box.scrollTo({ top: y }), y: () => box.scrollTop, all: () => box.scrollHeight };
  }
  // Number n (or the one that fits these words), scrolling on until it's there. Lists that forget what scrolled away are fine: the order is remembered.
  async function nth(c) {
    const kind = String(c.kind || '').toLowerCase().replace(/s$/, ''); const want = Number(c.n) || 1; const words = flat(c.about).toLowerCase().split(/\W+/).filter((w) => w.length > 1);
    const order = []; const known = new Map(); const roll = roller(); const from = roll.y();
    const key = (x) => videoId(x.url) || x.url || x.key;                       // two e-mails can have the same words: the second one is another one
    const take = () => { const twin = new Map(); for (const x of items(kind)) { const n = twin.get(x.title) || 0; twin.set(x.title, n + 1); x.key = n ? `${x.title} #${n + 1}` : x.title; const k = key(x); if (!known.has(k)) order.push(k); known.set(k, x); } };
    const fits = (x) => { const t = ` ${x.title.toLowerCase().split(/\W+/).join(' ')} `; return words.filter((w) => t.includes(` ${w}`)).length / words.length; };
    const pick = () => (words.length ? [...known.values()].map((x) => [fits(x), x]).filter((x) => x[0] >= 0.6).sort((a, b) => b[0] - a[0]).map((x) => x[1])[0] : want > 0 ? known.get(order[want - 1]) : null);
    const end = Date.now() + (c.ms || 14000); take();
    for (const t = Date.now(); known.size < 2 && Date.now() - t < 5000;) { await wait(150); take(); }      // the page is still loading
    for (let quiet = 0; !pick() && quiet < 3 && Date.now() < end;) {
      const had = known.size; const tall = roll.all(); const y = roll.y(); roll.by(innerHeight * 0.85);
      for (let i = 0; i < 9 && known.size === had; i++) { await wait(i ? 100 : 60); take(); if (known.size === had && roll.y() !== y && roll.y() + innerHeight < tall - 60 && i > 1) break; }
      quiet = known.size > had || roll.y() !== y || roll.all() > tall ? 0 : quiet + 1;
    }
    let x = pick() || (want < 0 && !words.length ? known.get(order[order.length + want]) : null);
    if (!x) { roll.to(from); throw new Error(words.length ? `nothing on this page fits "${flat(c.about).slice(0, 60)}"` : known.size ? `there are only ${known.size} here` : 'I see no list on this page'); }
    for (let i = 0; !x.a.isConnected && i < 12; i++) { roll.by(-innerHeight * 0.7); await wait(140); take(); x = known.get(key(x)); }
    x.a.scrollIntoView({ block: 'center' }); await wait(60);
    if (!x.a.isConnected) { take(); x = known.get(key(x)); }                   // scrolling there drew the list again
    const r = x.a.getBoundingClientRect();
    return { el: idOf(x.a), name: x.title, url: x.url, at: order.indexOf(key(x)) + 1, of: known.size, before: order.slice(0, 8).map((k) => known.get(k).title.slice(0, 40)), r: [r.left, r.top, r.right, r.bottom].map(Math.round), w: innerWidth };
  }
  function tables() {
    const out = [];
    for (const t of deep(document, 'table,[role=table],[role=grid]')) {
      if (!shown(t) || t.querySelector('table')) continue;
      const rows = [...t.querySelectorAll('tr,[role=row]')].slice(0, 300).map((r) => [...r.querySelectorAll('th,td,[role=cell],[role=columnheader],[role=rowheader],[role=gridcell]')].slice(0, 30).map((c) => flat(c.innerText).slice(0, 300))).filter((r) => r.some(Boolean));
      if (rows.length > 1 && rows[0].length > 1) out.push({ name: flat((t.caption && t.caption.innerText) || t.getAttribute('aria-label') || '').slice(0, 80), rows });
    }
    return out.sort((a, b) => b.rows.length * b.rows[0].length - a.rows.length * a.rows[0].length).slice(0, 8);
  }
  function media(c) {
    const all = [...deep(document, 'video,audio')].filter((x) => x.currentSrc || x.srcObject); const v = all.sort((a, b) => (b.offsetWidth * b.offsetHeight) - (a.offsetWidth * a.offsetHeight) || (a.paused - b.paused))[0];
    if (!v) throw new Error('there is no video or music on this page');
    if (c.act === 'play') { const p = v.play(); if (p) p.catch(() => {}); } if (c.act === 'pause') v.pause();
    if (c.by) v.currentTime = Math.max(0, Math.min(v.duration || 1e9, v.currentTime + Number(c.by)));
    if (c.at !== undefined && c.at !== null && c.at !== '') v.currentTime = Math.max(0, Math.min((v.duration || 1e9) - .5, Number(c.at)));
    if (c.speed) v.playbackRate = Math.max(.25, Math.min(4, Number(c.speed)));
    if (c.volume !== undefined && c.volume !== null && c.volume !== '') { v.muted = false; v.volume = Math.max(0, Math.min(1, Number(c.volume) / 100)); }
    if (c.act === 'mute') v.muted = true; if (c.act === 'unmute') v.muted = false;
    if (c.act === 'captions') { const b = document.querySelector('.ytp-subtitles-button'); if (b) b.click(); else if (v.textTracks.length) v.textTracks[0].mode = v.textTracks[0].mode === 'showing' ? 'hidden' : 'showing'; else throw new Error('this video has no captions'); }
    return new Promise((done) => setTimeout(() => done({ playing: !v.paused, at: Math.round(v.currentTime), of: Math.round(v.duration || 0), speed: v.playbackRate, volume: Math.round(v.volume * 100), muted: v.muted }), 180));
  }

  const DO = {
    info: () => ({ selection: flat(String(getSelection())).slice(0, 4000), w: innerWidth, h: innerHeight, words: (document.body.innerText || '').length }),
    elements,
    click(c) {
      const e = get(c.el);
      if (secret(e)) throw new Error('that is a private box: you must do that yourself');
      if (e.tagName === 'INPUT' && e.type === 'file') throw new Error('choosing a file only works with your own click');
      if (e.disabled || e.getAttribute('aria-disabled') === 'true') throw new Error('that is disabled right now');
      const a = e.closest('a[href]');
      if (a && a.target === '_blank' && /^https?:/.test(a.href)) return { open: a.href, changed: true };
      if (a && !c.double && /^https?:/.test(a.href) && a.href.split('#')[0] !== location.href.split('#')[0]) { setTimeout(() => press(e), 40); return { leaves: true, changed: true }; }      // answer first: a page that is gone can't
      return reacts(() => { press(e, c.double ? 'double' : 'click'); return { leaves: !!(a && /^https?:/.test(a.href) && a.href.split('#')[0] !== location.href.split('#')[0]) }; });
    },
    type(c) {
      const e = get(c.el);
      if (secret(e)) throw new Error('that is a private box: you must fill it in yourself');
      e.scrollIntoView({ block: 'center' }); e.focus({ preventScroll: true });
      if (e.isContentEditable) {
        const had = flat(e.innerText); const s = getSelection(); s.selectAllChildren(e); if (had && !c.replace) s.collapseToEnd();
        const ok = document.execCommand('insertText', false, (had && !c.replace ? ' ' : '') + c.text);
        if (!ok || !flat(e.innerText).includes(flat(c.text).slice(0, 60))) throw new Error('this box does not take text that way');
      } else if (/^(INPUT|TEXTAREA)$/.test(e.tagName)) { setText(e, c.text); if (e.value !== c.text && flat(e.value) !== flat(c.text)) throw new Error('the box did not take that text'); } else throw new Error('that is not a text box');
      return reacts(() => { if (c.submit) enter(e); return { value: valueOf(e), leaves: false }; }, c.submit ? 900 : 150);
    },
    choose(c) {
      const e = get(c.el);
      if (e.tagName !== 'SELECT') throw new Error('that is not a list');
      const all = [...e.options]; const o = all.find((x) => sameWords(x.text, c.text)) || all.find((x) => flat(x.text).toLowerCase().startsWith(flat(c.text).toLowerCase())) || all.find((x) => flat(x.text).toLowerCase().includes(flat(c.text).toLowerCase()));
      if (!o) throw new Error(`the list has: ${all.slice(0, 12).map((x) => flat(x.text)).join(', ')}`);
      return reacts(() => { e.value = o.value; e.dispatchEvent(new Event('input', { bubbles: true })); e.dispatchEvent(new Event('change', { bubbles: true })); return { value: flat(o.text) }; }, 300);
    },
    slide(c) { const e = get(c.el); if (e.type !== 'range') throw new Error('that is not a slider'); setText(e, String(c.value)); return { value: e.value }; },
    enter: (c) => reacts(() => { const e = c.el ? get(c.el) : document.activeElement; enter(e); return {}; }, 900),
    focused() { const e = document.activeElement; return { kind: e && e !== document.body ? kindOf(e) : '', pw: !!e && secret(e), name: e ? nameOf(e) : '', text: e && !secret(e) ? (e.isContentEditable ? e.innerText : /^(INPUT|TEXTAREA)$/.test(e.tagName) ? e.value : '') : '' }; },
    text: () => ({ text: (main().innerText || '').slice(0, 30000) }),
    results: () => ({ results: results() }),
    nth,
    tables: () => ({ tables: tables() }),
    media,
    scroll(c) {
      const t = roller(); const h = innerHeight * .85; const y0 = t.y();
      if (c.to === 'top') t.to(0); else if (c.to === 'bottom') t.to(1e9); else t.by(c.to === 'up' ? -h : h);
      return new Promise((done) => setTimeout(() => { const y = t.y(); done({ moved: y !== y0, y: Math.round(y) }); }, 120));
    },
    find(c) {
      const want = flat(c.text).toLowerCase(); if (!want) throw new Error('find what?');
      const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT); let n; let hit = null; let count = 0;
      while ((n = w.nextNode())) { if (flat(n.data).toLowerCase().includes(want) && n.parentElement && shown(n.parentElement)) { count++; hit = hit || n; } }
      if (!hit) throw new Error(`the page does not say: ${flat(c.text).slice(0, 60)}`);
      const e = hit.parentElement; e.scrollIntoView({ block: 'center' }); const i = hit.data.toLowerCase().indexOf(want);
      const r = document.createRange(); if (i >= 0) { r.setStart(hit, i); r.setEnd(hit, Math.min(hit.data.length, i + want.length)); } else r.selectNodeContents(e);
      const s = getSelection(); s.removeAllRanges(); s.addRange(r);
      const b = near(e, 'button,summary,a[href],[role=button],[role=tab],[role=link]'); const says = b ? nameOf(b) : '';
      return { count, around: flat(e.innerText).slice(0, 300), button: b && says.split(' ').length <= 6 && !secret(b) ? { el: idOf(b), name: says } : undefined };
    },
  };
  window.__featherfall = async (c) => { try { if (!Object.hasOwn(DO, c.do)) return { error: 'unknown' }; return await DO[c.do](c); } catch (e) { return { error: String(e.message || e).slice(0, 220) }; } };
})();
