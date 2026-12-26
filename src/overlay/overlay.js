// Featherfall overlay renderer: the feather that flies out of the notch to point at things (notch.js is its home), plus ink that
// draws itself in and erases itself. Commands arrive from the main process.
(() => {
  const NS = 'http://www.w3.org/2000/svg';
  const layer = document.getElementById('layer');
  const buddy = document.getElementById('buddy');
  const bubble = document.getElementById('bubble');
  const subs = document.getElementById('subs');
  const subMain = document.getElementById('sub-main');
  const subSmall = document.getElementById('sub-small');
  let subTimer = null;
  let answerUntil = 0;
  const board = document.getElementById('board');
  const boardImgs = [document.getElementById('board-img-a'), document.getElementById('board-img-b')];
  let boardFront = 0;

  // Whiteboard: each step's SVG is shown as an image, so its CSS animations play
  // (live drawing) but any script inside could never run.
  function svgUrl(svg) {
    const bytes = new TextEncoder().encode(svg);
    let bin = '';
    for (let i = 0; i < bytes.length; i += 0x8000) bin += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
    return `data:image/svg+xml;base64,${btoa(bin)}`;
  }
  let boardWas = null;
  let boardAt = null;                        // where you asked for the drawing, kept until it's removed
  function boardPlace(where) {
    boardAt = where;
    if (!where) { board.style.transform = ''; return; }
    const k = where.scale || 0.6; const b = { w: board.offsetWidth * k, h: board.offsetHeight * k };
    const x = Math.max(b.w / 2, Math.min(innerWidth - b.w / 2, where.x * innerWidth));
    const y = Math.max(b.h / 2, Math.min(innerHeight - b.h / 2, where.y * innerHeight));
    board.style.transform = `translate(calc(-50% + ${x - innerWidth / 2}px), ${y - board.offsetHeight / 2 - board.offsetTop}px) scale(${k})`;
  }
  function boardCommand(c) {
    const at = boardAt || { x: 0.5, y: 0.45, scale: 1 };
    if (c.action === 'place' || c.action === 'nudge') boardWas = boardAt;
    if (c.action === 'place') boardPlace({ x: c.fx, y: c.fy, scale: Math.min(at.scale, 0.6) });
    if (c.action === 'nudge') boardPlace({ ...at, x: at.x + (c.dx || 0), y: at.y + (c.dy || 0) });
    if (c.action === 'bigger') boardPlace({ ...at, scale: Math.min(1.3, at.scale * 1.3) });
    if (c.action === 'smaller') boardPlace({ ...at, scale: Math.max(0.25, at.scale / 1.3) });
    if (c.action === 'home') boardPlace(null);
    if (c.action === 'unmove') boardPlace(boardWas);
  }
  function boardOpen() {
    boardImgs.forEach((im) => { im.classList.remove('on'); im.removeAttribute('src'); });
    window.Model3D.close();
    board.classList.add('show');
  }
  function boardStep(c) {
    if (!board.classList.contains('show')) boardOpen();
    const count = c.total > 1 ? `${c.n} / ${c.total}` : '';
    if (c.update_only) { if (c.hint) showSub(c.hint, count, 6000, false); return; }
    if (c.say) showSub(c.say, count, 60000, false);
    if (c.model) { boardImgs.forEach((im) => im.classList.remove('on')); board.classList.add('three'); window.Model3D.show(c.model, c.keep); if (c.keep !== true) boardPlace(boardAt); }
    if (c.focus) window.Model3D.focus(c.focus);
    if (c.svg) {
      board.classList.remove('three'); window.Model3D.close();
      const back = boardImgs[1 - boardFront];
      back.src = svgUrl(c.svg);        // a fresh image restarts the drawing animation
      back.classList.add('on');
      boardImgs[boardFront].classList.remove('on');
      boardFront = 1 - boardFront;
    }
  }
  function boardClose() { board.classList.remove('show', 'away'); boardPlace(null); }
  let answerTimer = null;
  const reduceMotion = matchMedia('(prefers-reduced-motion: reduce)').matches;

  const TIP = { x: 6, y: 58 };              // the tip of the quill inside the 64 px picture: exactly there it points
  let pos = { x: innerWidth / 2, y: 4 };
  let out = false;                           // is the feather out, or at home in the notch?
  let homeTimer = null;
  let queue = Promise.resolve();             // drawing steps play in order, never on top of each other
  let generation = 0;                        // bumps on clear, so stale steps are dropped
  const items = new Map();                   // id -> svg element, for erase
  let bubbleTimer = null;

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

  function place(x, y) { buddy.style.transform = `translate(${x - TIP.x}px, ${y - TIP.y}px)`; }
  place(pos.x, pos.y);
  function paintBuddy() {                    // the same feather as in the notch, upright like a quill that writes
    const k = window.devicePixelRatio || 1; buddy.width = 64 * k; buddy.height = 64 * k; const c = buddy.getContext('2d'); c.scale(k, k);
    window.drawFeather(c, { x: 27, y: 31, rot: -0.9, len: 56, barb: 11, wave: 0, t: 0.6, edge: true });
  }
  paintBuddy(); addEventListener('resize', paintBuddy);

  // It leaves the notch when there's something to show, and floats back when nothing more comes.
  function leave() {
    clearTimeout(homeTimer);
    if (out) return;
    out = true; const at = window.Notch.spot(); pos = { x: at.x - 9, y: at.y + 10 }; place(pos.x, pos.y); window.Notch.lend(true);
    buddy.style.opacity = 1; if (!reduceMotion) buddy.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 110 });
  }
  function goHomeAfter(ms) { clearTimeout(homeTimer); homeTimer = setTimeout(goHome, ms); }
  async function goHome() {
    if (!out) return;
    const to = window.Notch.spot(); const from = { ...pos }; out = false; pos = { x: to.x, y: to.y };
    const dist = Math.hypot(to.x - from.x, to.y - from.y); const ms = reduceMotion ? 0 : Math.min(900, 420 + dist * 0.45);
    if (!ms) { buddy.style.opacity = 0; window.Notch.lend(false); return; }
    const frames = []; const side = to.x > from.x ? 1 : -1;
    for (let i = 0; i <= 24; i++) {                       // upwards like a feather in warm air: swinging, slower at the end
      const t = i / 24; const e = 1 - (1 - t) ** 2.2; const swing = Math.sin(t * 8.5) * (1 - t) * Math.min(46, dist * 0.12);
      frames.push({ transform: `translate(${from.x + (to.x - from.x) * e + swing * side - TIP.x}px, ${from.y + (to.y + 8 - from.y) * e - TIP.y}px) rotate(${(swing * 0.42).toFixed(2)}deg) scale(${(1 - 0.5 * e).toFixed(3)})`, opacity: t < 0.86 ? 1 : (1 - t) / 0.14 });
    }
    const flight = buddy.animate(frames, { duration: ms, easing: 'linear' });
    buddy.style.opacity = 0;
    flight.onfinish = () => { if (!out) window.Notch.lend(false); };
  }

  // Flight: a curved arc (not a straight line), and the pointer grows a little mid-flight,
  // then settles back to normal size as it lands. Speed grows with distance but stays snappy.
  const SAMPLES = 18;
  async function glide(x, y, quick) {
    leave();
    const from = { ...pos };
    const dist = Math.hypot(x - from.x, y - from.y);
    const ms = reduceMotion ? 0 : quick ? Math.min(260, 90 + dist * 0.16) : Math.min(560, 140 + dist * 0.35);
    pos = { x, y };
    if (ms === 0 || dist < 4) { buddy.style.transition = 'none'; place(x, y); return; }

    // Control point: lift the path sideways (toward the top of the screen) for a natural arc.
    const mx = (from.x + x) / 2;
    const my = (from.y + y) / 2;
    let nx = -(y - from.y) / dist;
    let ny = (x - from.x) / dist;
    if (ny > 0) { nx = -nx; ny = -ny; }
    const lift = Math.min(140, dist * 0.22);
    const cx = mx + nx * lift;
    const cy = my + ny * lift;
    const frames = [];
    for (let i = 0; i <= SAMPLES; i++) {
      const t = i / SAMPLES;
      const px = (1 - t) * (1 - t) * from.x + 2 * (1 - t) * t * cx + t * t * x;
      const py = (1 - t) * (1 - t) * from.y + 2 * (1 - t) * t * cy + t * t * y;
      const scale = 1 + 0.22 * Math.sin(Math.PI * t);         // biggest in the middle of the flight
      const tilt = Math.max(-26, Math.min(26, (x - from.x) * 0.05)) * Math.sin(Math.PI * t);          // leans into the turn
      frames.push({ transform: `translate(${px - TIP.x}px, ${py - TIP.y}px) rotate(${tilt.toFixed(2)}deg) scale(${scale.toFixed(3)})` });
    }
    buddy.style.transition = 'none';
    const anim = buddy.animate(frames, { duration: ms, easing: 'cubic-bezier(.3,.7,.2,1)' });
    place(x, y);
    await new Promise((r) => { anim.onfinish = r; anim.oncancel = r; });
  }

  function svgEl(tag, attrs) {
    const e = document.createElementNS(NS, tag);
    for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
    return e;
  }

  // Ink draws itself in like a pen stroke.
  async function ink(node, { id, ttl, ms = 420 } = {}) {
    node.classList.add('ink');
    layer.appendChild(node);
    if (!reduceMotion && typeof node.getTotalLength === 'function') {
      const L = node.getTotalLength();
      node.style.strokeDasharray = `${L}`;
      node.style.strokeDashoffset = `${L}`;
      node.getBoundingClientRect();
      node.style.transition = `stroke-dashoffset ${ms}ms ease-out`;
      node.style.strokeDashoffset = '0';
      await sleep(ms);
    }
    if (tentativeNext) { node.classList.add('tentative'); }
    track(node, id, ttl);
    return node;
  }
  let tentativeNext = false;

  function solidify(ids) {
    for (const id of ids || []) {
      const n = items.get(id);
      if (n) { n.classList.remove('tentative'); n.style.strokeDasharray = 'none'; }
    }
  }

  // Subtitles: one place for text, at the bottom of the screen.
  function showSub(text, small, ttl, you) {
    subMain.textContent = text || '';
    subSmall.textContent = small || '';
    subs.classList.toggle('you', Boolean(you));
    subs.classList.toggle('show', Boolean(text));
    clearTimeout(subTimer);
    if (text && ttl) subTimer = setTimeout(() => subs.classList.remove('show'), ttl);
  }

  // Answers live in the notch. While a drawing or a lesson is up, they stay subtitles at the bottom, next to it.
  const drawing = () => board.classList.contains('show') || document.getElementById('model').classList.contains('show');
  function showAnswer(text, append, ttl, c = {}) {
    if (!drawing()) { subs.classList.remove('show'); return window.Notch.answer(text, ttl, { append, buttons: c.buttons, tick: c.tick }); }
    window.Notch.answer('', 0);
    const full = append && performance.now() < answerUntil ? `${subMain.textContent}\n${text}` : text;
    const ms = Math.min(ttl || 20000, 2500 + full.length * 70);     // reading time, then it's gone
    answerUntil = performance.now() + ms;
    showSub(full, '', ms, false);
  }

  function track(node, id, ttl) {
    if (id) { erase(id); items.set(id, node); }
    if (ttl) setTimeout(() => fadeOut(node, id), ttl);
  }

  function fadeOut(node, id) {
    node.classList.add('fade');
    setTimeout(() => node.remove(), 380);
    if (id && items.get(id) === node) items.delete(id);
  }

  function erase(id) {
    const n = items.get(id);
    if (n) fadeOut(n, id);
  }

  function clearAll() {
    generation++;
    queue = Promise.resolve();
    for (const n of [...layer.children]) n.remove();
    items.clear();
    hideBubble();
    answerUntil = 0;
    subs.classList.remove('show');
    window.Notch.clear(); goHomeAfter(0);
    boardClose();
    window.Model3D.close();
  }

  function showBubble(text, x, y, ms) {
    bubble.textContent = text;
    const w = Math.min(340, Math.max(160, text.length * 7.5));
    const left = Math.min(Math.max(12, x + 22), innerWidth - w - 40);
    // When an answer bubble is already below the pointer, put the label above it instead.
    const below = true;
    const top = Math.min(Math.max(12, below ? y + 22 : y - 56), innerHeight - 120);
    bubble.style.left = `${left}px`;
    bubble.style.top = `${top}px`;
    bubble.classList.add('show');
    clearTimeout(bubbleTimer);
    bubbleTimer = setTimeout(hideBubble, Math.min(ms || 2600, 2600));
  }
  function hideBubble() { bubble.classList.remove('show'); }

  async function pulseAt(x, y) {
    const ring = svgEl('circle', { cx: x, cy: y, r: 6, class: 'pulse' });
    layer.appendChild(ring);
    if (!reduceMotion) {
      ring.animate(
        [{ r: 6, opacity: 1 }, { r: 34, opacity: 0 }],
        { duration: 650, easing: 'ease-out' },
      );
    }
    setTimeout(() => ring.remove(), 700);
  }

  const handlers = {
    async point(c) {
      await glide(c.x, c.y);
      pulseAt(c.x, c.y);
      if (c.label) showBubble(c.label, c.x, c.y, c.ttl);
      goHomeAfter(Math.max(1600, Math.min(c.ttl || 3200, 9000)));
    },
    async tap(c) {                           // a click, or with x2/y2 something that's pulled over there
      await glide(c.x, c.y, true);
      pulseAt(c.x, c.y);
      if (typeof c.x2 === 'number') { const line = ink(svgEl('path', { d: `M${c.x} ${c.y} L${c.x2} ${c.y2}`, class: 'trail' }), { ttl: 700, ms: 320 }); await glide(c.x2, c.y2); pulseAt(c.x2, c.y2); await line; }
      goHomeAfter(1300);
    },
    async circle(c) {
      await glide(c.x + c.r * 0.7, c.y + c.r * 0.7);
      await ink(svgEl('circle', { cx: c.x, cy: c.y, r: c.r }), c);
    },
    async box(c) {
      await glide(c.x + c.w, c.y + c.h);
      await ink(svgEl('rect', { x: c.x, y: c.y, width: c.w, height: c.h, rx: 10 }), c);
    },
    async arrow(c) {
      const ang = Math.atan2(c.y2 - c.y1, c.x2 - c.x1);
      const head = 16;
      const a1 = ang + Math.PI * 0.82;
      const a2 = ang - Math.PI * 0.82;
      const d = `M${c.x1} ${c.y1} L${c.x2} ${c.y2} ` +
        `M${c.x2 + head * Math.cos(a1)} ${c.y2 + head * Math.sin(a1)} L${c.x2} ${c.y2} ` +
        `L${c.x2 + head * Math.cos(a2)} ${c.y2 + head * Math.sin(a2)}`;
      await glide(c.x1, c.y1);
      const p = ink(svgEl('path', { d }), c);
      await glide(c.x2, c.y2);
      await p;
    },
    async path(c) {
      if (!c.points || c.points.length < 2) return;
      const d = c.points.map(([x, y], i) => `${i ? 'L' : 'M'}${x} ${y}`).join(' ');
      const [sx, sy] = c.points[0];
      await glide(sx, sy);
      await ink(svgEl('path', { d }), { ...c, ms: Math.min(1200, 200 + c.points.length * 8) });
    },
    async text(c) {
      // Whiteboard label: written in place, without moving the pointer.
      const t = svgEl('text', { x: c.x, y: c.y, class: 'label-text', 'text-anchor': 'middle', 'dominant-baseline': 'middle' });
      t.textContent = c.text || '';
      layer.appendChild(t);
      t.getBoundingClientRect();
      t.classList.add('on');
      track(t, c.id, c.ttl);
      await sleep(reduceMotion ? 0 : 120);
    },
    async say(c) {
      const x = typeof c.x === 'number' ? c.x : pos.x;
      const y = typeof c.y === 'number' ? c.y : pos.y;
      showBubble(c.text || '', x, y, c.ttl);
      await sleep(Math.min(2500, 600 + (c.text || '').length * 25));
    },
  };

  window.featherfall.onCommand((c) => {
    if (c.op === 'level') return window.Notch.level(c.v);
    if (c.op === 'timers') return window.Notch.timers(c.rows);
    // Instant commands skip the queue.
    if (c.op === 'clear') return clearAll();
    if (c.op === 'erase') return erase(c.id);
    if (c.op === 'status') return window.Notch.status(c.mode, c.text, c.n, c.of);
    if (c.op === 'caption') return window.Notch.caption(c.text, c.ttl);
    if (c.op === 'answer') return showAnswer(c.text, c.append, c.ttl, c);
    if (c.op === 'solid') return solidify(c.ids);
    if (c.op === 'board') return boardOpen(c.title);
    if (c.op === 'board_step') return boardStep(c);
    if (c.op === 'board_close') { subs.classList.remove('show'); window.Model3D.close(); return boardClose(); }
    if (c.op === 'model3d') { boardClose(); return window.Model3D.show(c); }
    if (c.op === 'model_cmd') { if (!board.classList.contains('three') && board.classList.contains('show')) return boardCommand(c); if (c.action === 'place' || c.action === 'nudge') board.classList.add('away'); return window.Model3D.command(c); }
    if (c.op === 'model_close') return window.Model3D.close();
    const fn = handlers[c.op];
    if (!fn) return;
    const gen = generation;
    queue = queue.then(async () => {
      if (gen !== generation) return;
      tentativeNext = Boolean(c.tentative);
      await fn(c);
      if (c.op !== 'point' && c.op !== 'tap') goHomeAfter(2200);
    }).catch((e) => console.error(e));
  });
})();
