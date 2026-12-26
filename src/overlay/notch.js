// The notch: a small black drop that grows out of the top edge, right under the camera. A white feather falls into it, swings,
// opens, and its barbs move with the voice. It writes along while Featherfall works, and floats back up when it's done.
// Everything is drawn on one small canvas, and nothing runs while it rests.
(() => {
  const $ = (id) => document.getElementById(id);
  const cv = $('notch-ink'); const g = cv.getContext('2d'); const words = $('notch-words');
  const ruler = $('notch-ruler');
  const CW = 520; const CH = 300; const calm = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v)); const mix = (a, b, t) => a + (b - a) * t;

  // ---- springs: everything that moves is one of these, so every change of shape is smooth and can be interrupted ----
  const spring = (x, k = 420, c = 33) => ({ x, to: x, v: 0, k, c });
  const S = { w: spring(40, 330, 27), h: spring(3, 300, 25), fx: spring(0), fy: spring(-22, 260, 24), rot: spring(-0.95, 240, 22), len: spring(24, 330, 28), barb: spring(4.6, 330, 28), wave: spring(0, 200, 24), glow: spring(0, 160, 24), lean: spring(0, 260, 24), here: spring(1, 300, 30) };
  function step(dt) {
    let moving = false;
    for (const s of Object.values(S)) {
      for (let left = dt; left > 0; left -= 0.004) { const h = Math.min(left, 0.004); s.v += (s.k * (s.to - s.x) - s.c * s.v) * h; s.x += s.v * h; }
      if (Math.abs(s.to - s.x) > 0.02 || Math.abs(s.v) > 0.4) moving = true; else { s.x = s.to; s.v = 0; }
    }
    return moving;
  }

  // ---- how loud it was in the last seconds: the barbs show it, from the quill to the tip ----
  const level = new Float32Array(64); let head = 0; let loud = 0; let heard = 0;
  const at = (ago) => { const i = head - ago; const a = Math.floor(i); const f = i - a; const m = level.length; return level[((a % m) + m) % m] * (1 - f) + level[((a + 1) % m + m) % m] * f; };
  const feather = (c, o) => window.drawFeather(c, o, at, loud);

  // ---- the drop itself: it's one piece with the screen's edge, and its lower side bends a little while it moves ----
  function drop(w, h, bend) {
    const l = CW / 2 - w / 2; const r = CW / 2 + w / 2; const ear = clamp(h * 0.42, 1.5, 9); const q = clamp(Math.min(h / 2, w / 2), 1, 17);
    g.beginPath(); g.moveTo(l - ear, 0); g.quadraticCurveTo(l, 0, l, ear); g.lineTo(l, h - q);
    g.quadraticCurveTo(l, h, l + q, h); g.quadraticCurveTo(CW / 2, h + bend, r - q, h); g.quadraticCurveTo(r, h, r, h - q);
    g.lineTo(r, ear); g.quadraticCurveTo(r, 0, r + ear, 0); g.closePath();
  }

  // ---- what it's showing ----
  const now = { mode: 'rest', say: '', step: '', n: 0, of: 0, card: '', ask: null, follow: false, timers: [], tick: false };
  let cardUntil = 0; let restAt = 0; let falls = null; let rises = null; let kind = ''; let shown = null; let stepUntil = 0; let since = 0;
  const T = () => performance.now();

  const fit = (cls, text, max) => { ruler.className = cls; ruler.style.maxWidth = `${max}px`; ruler.textContent = text; const r = ruler.getBoundingClientRect(); return { w: Math.ceil(r.width), h: Math.ceil(r.height) }; };
  const clock = (ms) => { const s = Math.max(0, Math.ceil(ms / 1000)); const h = Math.floor(s / 3600); const p = (v) => String(v).padStart(2, '0'); return `${h ? `${h}:${p(Math.floor((s % 3600) / 60))}` : Math.floor(s / 60)}:${p(s % 60)}`; };

  // Which picture belongs to what's going on: size of the drop, where the feather is, which words.
  function aim() {
    const t = T(); const m = now; let v;
    const icon = (w, y = 17.5) => ({ fx: -w / 2 + 21, fy: y, rot: -0.95, len: 25, barb: 5.4, wave: 0 });
    const soon = m.timers.length ? m.timers.reduce((a, b) => (a.end < b.end ? a : b)) : null;
    if (m.card && t < cardUntil) {
      const wide = m.card.length > 260 ? 420 : 330; const f = fit('card', m.card, wide); const tall = Math.min(f.h, 212); const btn = m.ask ? 38 : 0;
      const w = Math.max(f.w + 58, m.ask ? 210 : 96); const h = Math.max(36, tall + 21 + btn);
      v = { kind: 'card', w, h, ...icon(w, tall < 24 ? 18 : 20), words: m.card, tall, long: f.h > tall };
    } else if (m.mode === 'listening') {
      if (m.say) { const f = fit('line', m.say, 2000); const w = clamp(f.w + 40, 150, 350); v = { kind: 'say', w, h: 56, fx: 0, fy: 17, rot: 0, len: 92, barb: 9.5, wave: 1, words: m.say }; }
      else v = m.follow ? { kind: '', w: 78, h: 21, fx: 0, fy: 10.5, rot: 0, len: 52, barb: 6, wave: 1 } : { kind: '', w: 142, h: 34, fx: 0, fy: 17, rot: 0, len: 100, barb: 11, wave: 1 };
    } else if (m.mode === 'thinking') {
      v = m.step && t < stepUntil ? null : { kind: '', w: 112, h: 32, fx: 0, fy: 16, rot: 0, len: 74, barb: 9, wave: 1 };
    }
    if (!v && (m.mode === 'acting' || m.mode === 'thinking')) {
      const text = m.step || 'Working'; const f = fit('line', text, 2000); const c = m.of > 1 ? 34 : 0; const w = clamp(f.w + 56 + c, 104, 340);
      v = { kind: 'step', w, h: 34, ...icon(w), words: text, count: m.of > 1 ? `${m.n}/${m.of}` : '' };
    }
    if (!v && soon) { const w = clamp(fit('line', soon.label || '', 90).w, 0, 90) + 98; v = { kind: 'timer', w, h: 30, ...icon(w, 15.5), words: soon.label || '', count: clock(soon.end - Date.now()) }; }
    if (!v) v = t < restAt ? { kind: '', w: 64, h: 7, fx: 0, fy: -24, rot: -0.95, len: 24, barb: 4.6, wave: 0 } : { kind: '', w: 38, h: 3, fx: 0, fy: -24, rot: -0.95, len: 24, barb: 4.6, wave: 0, rest: true };
    const was = shown; shown = v;
    S.w.to = v.w; S.h.to = v.h; S.glow.to = m.mode === 'listening' ? 1 : m.mode === 'thinking' ? 0.55 : 0;
    const inside = v.fy > 0; const wasInside = was && was.fy > 0;
    if (inside && !wasInside && !calm) fall(v); else if (!inside && wasInside && !calm) { rises = { t0: t, x: S.fx.x, y: S.fy.x }; falls = null; }
    if (!falls) for (const k of ['fx', 'fy', 'rot', 'len', 'barb', 'wave']) S[k].to = v[k];
    if (calm) for (const s of Object.values(S)) { s.x = s.to; s.v = 0; }
    write(v); tellPlace(v); wake();
  }

  // The signature: it falls in like a feather does, swinging, and opens when it lands.
  function fall(v) { rises = null; falls = { t0: T(), v }; S.wave.x = 0; S.wave.v = 0; S.wave.to = 0; }
  function falling(t) {
    const p = clamp((t - falls.t0) / 620, 0, 1); const v = shown; const e = 1 - Math.pow(1 - p, 2.6); const swing = Math.sin(p * 7.2) * Math.pow(1 - p, 1.25);
    const put = (k, x) => { S[k].x = x; S[k].v = 0; S[k].to = x; };
    put('fx', mix(0, v.fx, e) + 26 * swing); put('fy', mix(-20, v.fy, e)); put('rot', mix(-1.25, v.wave ? -0.35 : v.rot, e) + 0.75 * swing);
    const open = clamp((p - 0.42) / 0.58, 0, 1);
    if (open > 0) for (const k of ['len', 'barb', 'wave']) S[k].to = v[k]; else { put('len', 24); put('barb', 4.8); }
    if (p >= 1) { falls = null; for (const k of ['fx', 'fy', 'rot', 'len', 'barb', 'wave']) S[k].to = v[k]; }
  }

  // ---- words ----
  function write(v) {
    const key = `${v.kind}|${now.ask ? now.ask.join() : ''}`;
    if (key !== kind) {
      kind = key; words.replaceChildren(); words.className = v.kind;
      if (v.kind) {
        const p = document.createElement('p'); p.className = v.kind === 'card' ? 'card' : 'line'; words.append(p);
        if (v.kind === 'step' || v.kind === 'timer') { const b = document.createElement('b'); words.append(b); }
        if (v.kind === 'card' && now.ask) {
          const d = document.createElement('div'); d.className = 'btns';
          for (const label of now.ask) { const b = document.createElement('button'); b.textContent = label; b.addEventListener('click', () => { window.featherfall.press?.(label); now.card = ''; aim(); }); d.append(b); }
          words.append(d);
        }
        words.classList.remove('in'); words.getBoundingClientRect(); words.classList.add('in');
      }
    }
    if (!v.kind) return;
    const p = words.firstChild; const b = words.querySelector('b');
    if (p.textContent !== v.words) {
      p.textContent = v.words;
      if (v.kind === 'step') { p.getAnimations().forEach((a) => a.cancel()); p.animate([{ opacity: 0, transform: 'translateY(5px)' }, { opacity: 1, transform: 'none' }], { duration: 170, easing: 'ease-out' }); }
      if (v.kind === 'card') { p.style.width = `${v.w - 57}px`; p.style.maxHeight = `${v.tall}px`; p.scrollTop = 0; if (v.long) scrollSlowly(p); }
    }
    if (v.kind === 'say') { p.style.width = `${v.w - 40}px`; p.classList.toggle('long', p.scrollWidth > v.w - 38); p.scrollLeft = 1e6; }      // the newest words stay in sight
    if (b && b.textContent !== v.count) b.textContent = v.count;
    words.style.width = `${v.w}px`; words.classList.toggle('done', now.tick && v.kind === 'card');
    if (v.kind === 'timer') words.classList.toggle('soon', now.timers.some((x) => x.end - Date.now() < 10500));
  }
  function scrollSlowly(p) {
    const t0 = T(); const all = p.scrollHeight - p.clientHeight; const ms = Math.max(3000, cardUntil - t0 - 3500);
    const go = () => { if (!p.isConnected) return; p.scrollTop = all * clamp((T() - t0 - 1800) / ms, 0, 1); if (T() < cardUntil) requestAnimationFrame(go); }; go();
  }
  let told = '';
  function tellPlace(v) {                              // so the brain can leave it out of the pictures it looks at
    const r = v.rest ? [0, 0, 0, 0] : [innerWidth / 2 - v.w / 2 - 9, 0, innerWidth / 2 + v.w / 2 + 9, v.h + 3].map(Math.round);
    if (String(r) !== told) { told = String(r); window.featherfall.place?.(r); }
  }

  // ---- drawing ----
  let raf = 0; let last = 0; let beat = 0;
  function wake() { if (!raf) { last = T(); raf = requestAnimationFrame(frame); } }
  function frame(t0) {
    raf = 0; const t = T(); const dt = clamp((t - last) / 1000, 0.001, 0.034); last = t;
    if (falls) falling(t);
    let moving = step(dt) || Boolean(falls);
    head += dt * 20; const target = t - heard < 180 ? level[Math.floor(head) % level.length] : 0; loud += (target - loud) * Math.min(1, dt * 12);
    const live = ['listening', 'thinking'].includes(now.mode) && shown.wave || (now.mode === 'acting' && shown.kind === 'step') || t - heard < 900;
    draw(t / 1000);
    if ((now.card && t > cardUntil) || (stepUntil && t > stepUntil) || (restAt && t > restAt)) { if (t > cardUntil) { now.card = ''; now.ask = null; now.tick = false; } if (t > stepUntil) { stepUntil = 0; if (now.mode !== 'acting') now.step = ''; } if (t > restAt) restAt = 0; aim(); }
    if (moving || rises) { raf = raf || requestAnimationFrame(frame); return; }
    if (live) { beat++; raf = raf || requestAnimationFrame(calm ? () => setTimeout(() => frame(0), 200) : frame); return; }
    const next = Math.min(...[now.card && cardUntil, stepUntil, restAt, now.timers.length && t + 250].filter(Boolean), Infinity);
    if (next < Infinity) setTimeout(() => { if (now.timers.length) aim(); wake(); }, Math.max(16, next - t + 5));
  }
  const DPR = () => window.devicePixelRatio || 1; let scaled = 0;
  function draw(t) {
    if (scaled !== DPR()) { scaled = DPR(); cv.width = Math.round(CW * scaled); cv.height = Math.round(CH * scaled); }
    g.setTransform(scaled, 0, 0, scaled, 0, 0); g.clearRect(0, 0, CW, CH);
    const w = S.w.x; const h = Math.max(1, S.h.x); const bend = clamp(S.h.v * 0.011, -7, 9);
    if (h > 12) { g.save(); g.shadowColor = 'rgba(0,0,0,0.42)'; g.shadowBlur = 13 * scaled; g.shadowOffsetY = 3 * scaled; drop(w, h, bend); g.fillStyle = '#08080b'; g.fill(); g.restore(); } else { drop(w, h, bend); g.fillStyle = shown.rest ? 'rgba(8,8,11,0.78)' : '#08080b'; g.fill(); }
    g.save(); drop(w, h, bend); g.clip();
    if (S.glow.x > 0.02) {                                                               // a soft light along the lower rim, as bright as the voice
      const y = h + 6; const a = S.glow.x * (0.2 + 0.75 * loud); g.save(); g.translate(CW / 2, y); g.scale(1, clamp(h / w * 1.5, 0.2, 1)); const r = g.createRadialGradient(0, 0, 2, 0, 0, w * 0.6);
      r.addColorStop(0, `rgba(255,127,166,${0.6 * a})`); r.addColorStop(0.5, `rgba(151,98,232,${0.34 * a})`); r.addColorStop(1, 'rgba(110,100,255,0)'); g.fillStyle = r; g.fillRect(-w, -w, 2 * w, 2 * w); g.restore();
    }
    let x = CW / 2 + S.fx.x; let y = S.fy.x; let rot = S.rot.x;
    if (rises) { const p = clamp((T() - rises.t0) / 420, 0, 1); x += 12 * Math.sin(p * 6) * (1 - p); rot += 0.5 * Math.sin(p * 6) * (1 - p); if (p >= 1) rises = null; }
    if (now.mode === 'acting' && shown.kind === 'step' && !calm) { const s = Math.sin(t * 8.5); x += s * 0.9; y += Math.abs(Math.cos(t * 8.5)) * 0.9 - 0.4; rot += s * 0.075; }      // it writes along
    if (S.here.x > 0.02 && y > -14) feather(g, { x, y, rot, len: Math.max(6, S.len.x), barb: Math.max(0, S.barb.x), wave: clamp(S.wave.x, 0, 1), t, mood: now.mode === 'thinking' ? 'think' : '', alpha: clamp(S.here.x, 0, 1) });
    g.restore();
    words.style.height = `${Math.max(0, h)}px`; words.style.opacity = h > 14 ? 1 : 0;
  }

  // ---- the buttons: the overlay lets clicks through, except exactly on them ----
  let over = false;
  addEventListener('mousemove', (e) => {
    const b = now.ask && [...words.querySelectorAll('button')].some((x) => { const r = x.getBoundingClientRect(); return e.clientX > r.left - 4 && e.clientX < r.right + 4 && e.clientY > r.top - 4 && e.clientY < r.bottom + 4; });
    if (Boolean(b) !== over) { over = Boolean(b); window.featherfall.grab(over); }
  });

  window.Notch = {
    status(mode, text, n, of) {
      const before = now.mode; const idle = mode === 'idle';
      now.follow = mode === 'listening' && /follow/i.test(text || ''); now.mode = idle ? 'rest' : mode; now.n = n || 0; now.of = of || 0; clearTimeout(since);
      if (mode === 'listening' && before !== 'listening') now.say = '';
      if (mode === 'listening' && /dictat/i.test(text || '')) now.say = 'Dictating';
      if (mode === 'listening' && !now.follow && now.card && !now.ask) cardUntil = 0;
      if (mode === 'acting') { now.step = text || now.step; stepUntil = 0; }
      if (mode === 'thinking') { const plain = /^(thinking|working)/i.test(text || ''); if (!plain) { now.step = text || ''; stepUntil = T() + 60000; } else if (before !== 'acting' && before !== 'thinking') now.step = ''; else if (now.step) stepUntil = T() + 60000; }
      if (idle) {
        now.step = ''; stepUntil = 0; restAt = T() + 5000;
        const free = !now.card || T() > cardUntil;
        if (/say "/i.test(text || '')) { if (!now.hinted && free) { now.hinted = true; this.answer(text, 4500); return; } } else if (!/^ready$/i.test(text || '') && text && !now.card) { this.answer(text, 2200); return; }
      }
      aim();
    },
    caption(text, ttl) {
      if (!text) { now.say = ''; return aim(); }
      if (now.mode === 'listening' || now.mode === 'rest') { if (now.mode === 'rest') { this.answer(text, ttl || 2500); return undefined; } now.say = text; if (!now.ask) cardUntil = Math.min(cardUntil, T()); if (cardUntil <= T()) now.card = now.ask ? now.card : ''; return aim(); }
      now.step = text; stepUntil = T() + Math.max(1500, ttl || 2500); return aim();
    },
    answer(text, ttl, opt = {}) {
      if (!text) { now.card = ''; now.ask = null; cardUntil = 0; return aim(); }
      const ask = opt.buttons || (/say yes or no\.?\s*$/i.test(text) ? ['Yes', 'No'] : null);
      const full = opt.append && T() < cardUntil ? `${now.card}\n${text}` : text;
      now.card = (ask ? full.replace(/\s*say yes or no\.?\s*$/i, '') : full).trim(); now.ask = ask; now.tick = Boolean(opt.tick);
      cardUntil = T() + (ask ? ttl || 20000 : Math.min(ttl || 20000, 2300 + now.card.length * 62)); return aim();
    },
    level(v) { heard = T(); head = Math.floor(head) + 1; level[(Math.floor(head) + 1) % level.length] = clamp(Number(v) || 0, 0, 1); level[Math.floor(head) % level.length] = level[(Math.floor(head) + 1) % level.length]; if (shown && shown.fy > 0) wake(); },
    timers(rows) { now.timers = (rows || []).map((r) => ({ label: String(r.label || '').slice(0, 24), end: Number(r.end) })).filter((r) => r.end); aim(); },
    clear() { now.card = ''; now.ask = null; now.say = ''; now.step = ''; cardUntil = stepUntil = 0; aim(); },
    lend(on) { S.here.to = on ? 0 : 1; wake(); },              // the feather left to point at something
    spot() { const v = shown || { fx: 0, fy: 4 }; return { x: innerWidth / 2 + (v.fy > 0 ? v.fx : 0), y: Math.max(3, v.fy) }; },
    busy: () => Boolean(shown && !shown.rest),
  };
  aim();
})();
