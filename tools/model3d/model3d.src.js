// Floating 3D objects: no panel, just the object on your screen. Drag it to turn it, scroll to zoom.
import { WebGLRenderer, Scene, PerspectiveCamera, Group, Mesh, MeshStandardMaterial, HemisphereLight, DirectionalLight,
  BoxGeometry, SphereGeometry, CylinderGeometry, ConeGeometry, TorusGeometry, OctahedronGeometry, IcosahedronGeometry,
  CapsuleGeometry, BufferGeometry, Float32BufferAttribute, Box3, Vector3, EdgesGeometry, LineSegments, LineBasicMaterial, DoubleSide, Quaternion,
  LatheGeometry, ExtrudeGeometry, TubeGeometry, Shape, Path, Vector2, CatmullRomCurve3, DodecahedronGeometry, TetrahedronGeometry } from 'three';
import { RoundedBoxGeometry } from 'three/examples/jsm/geometries/RoundedBoxGeometry.js';

const el = document.getElementById('model');
const labelsEl = document.getElementById('model-labels');
let renderer, scene, camera, root, raf = 0, spin = 0.5, drag = null, over = false, zoom = 1, target = null, last = 0, labels = [], movers = [], clock = 0;
let checkAt = 0, outers = [], burst = 0, burstTo = 0, size = 1, sizeTo = 1, shift = { x: 0, y: 0 }, shiftTo = { x: 0, y: 0 }, carrying = null, before = { x: 0, y: 0 };
const n = (v, d) => (Number.isFinite(Number(v)) ? Math.max(-50, Math.min(50, Number(v))) : d);
const vec = (a, d) => [0, 1, 2].map((i) => n(Array.isArray(a) ? a[i] : undefined, d[i]));

function init() {
  if (renderer) return;
  renderer = new WebGLRenderer({ canvas: el, alpha: true, antialias: true });
  renderer.setPixelRatio(Math.min(2, devicePixelRatio));
  scene = new Scene();
  camera = new PerspectiveCamera(35, 1, 0.1, 100);
  camera.position.set(0, 1.2, 7.2); camera.lookAt(0, 0, 0);
  scene.add(new HemisphereLight(0xffffff, 0x556070, 1.7));
  const key = new DirectionalLight(0xffffff, 2.4); key.position.set(3, 5, 4); scene.add(key);
}

// A curved sheet: p.grid is rows of heights, spread over size[0] x size[2]
function sheet(p) {
  const g = new BufferGeometry(); const rows = p.grid.slice(0, 80); const m = rows[0].length; const s = vec(p.size, [4, 1, 4]);
  const xyz = []; const idx = [];
  rows.forEach((row, i) => { for (let j = 0; j < m; j++) xyz.push((j / (m - 1) - 0.5) * s[0], n(row[j], 0), (i / (rows.length - 1) - 0.5) * s[2]); });
  for (let i = 0; i < rows.length - 1; i++) for (let j = 0; j < m - 1; j++) { const a = i * m + j; idx.push(a, a + m, a + 1, a + 1, a + m, a + m + 1); }
  g.setAttribute('position', new Float32BufferAttribute(xyz, 3)); g.setIndex(idx); g.computeVertexNormals(); return g;
}

// Three shapes that can make almost anything:
//   lathe    a side profile [[radius, height], …] turned around, like clay on a wheel: bottles, bells, chess pieces
//   extrude  an outline [[x, y], …] cut out of a sheet and given a depth: gears, wings, guitars, letters
//   tube     a thick line through points [[x, y, z], …]: tails, handles, cables, springs
const pts = (a, max, dims) => (Array.isArray(a) ? a : []).slice(0, max).filter(Array.isArray).map((q) => Array.from({ length: dims }, (_, i) => n(q[i], 0)));

function lathe(p) {
  let q = pts(p.profile, 80, 2).map(([r, y]) => new Vector2(Math.max(0, r), y)); if (q.length < 2) return null;
  if (p.smooth !== false && q.length > 2) { const c = new CatmullRomCurve3(q.map((v) => new Vector3(v.x, v.y, 0)), false, 'catmullrom', 0.5); q = c.getPoints(Math.min(120, q.length * 9)).map((v) => new Vector2(Math.max(0, v.x), v.y)); }
  return new LatheGeometry(q, Math.max(3, Math.min(64, Math.round(n(p.sides, 44)))));
}

function outline(q, Kind, smooth) {
  const o = new Kind();
  if (smooth && q.length > 2) { const c = new CatmullRomCurve3(q.map(([x, y]) => new Vector3(x, y, 0)), true, 'catmullrom', 0.5); c.getPoints(Math.min(200, q.length * 10)).forEach((v, i) => (i ? o.lineTo(v.x, v.y) : o.moveTo(v.x, v.y))); }
  else q.forEach(([x, y], i) => (i ? o.lineTo(x, y) : o.moveTo(x, y)));
  o.closePath(); return o;
}

function extrude(p) {
  const q = pts(p.outline, 200, 2); if (q.length < 3) return null;
  const o = outline(q, Shape, p.smooth); for (const h of (Array.isArray(p.holes) ? p.holes : []).slice(0, 8)) { const k = pts(h, 80, 2); if (k.length > 2) o.holes.push(outline(k, Path, p.smooth)); }
  const depth = Math.max(0.01, n(p.depth, 0.2)); const b = Math.max(0, Math.min(depth / 2.2, n(p.bevel, Math.min(0.03, depth / 5))));
  const g = new ExtrudeGeometry(o, { depth: depth - 2 * b, bevelEnabled: b > 0, bevelThickness: b, bevelSize: b, bevelSegments: 3, curveSegments: 12 }); g.translate(0, 0, -depth / 2 + b); return g;
}

function tube(p) {
  const q = pts(p.path, 120, 3).map((a) => new Vector3(...a)); if (q.length < 2) return null;
  return new TubeGeometry(new CatmullRomCurve3(q, Boolean(p.closed)), Math.min(400, q.length * 12), Math.max(0.005, n(p.width, 0.05)), 12, Boolean(p.closed));
}

function geometry(p) {
  const made = p.shape === 'lathe' ? lathe(p) : p.shape === 'extrude' ? extrude(p) : p.shape === 'tube' ? tube(p) : null;
  if (made) { if (Array.isArray(p.size)) made.scale(...vec(p.size, [1, 1, 1]).map((v) => Math.max(0.02, Math.abs(v)))); return made; }
  if (p.shape === 'surface' && Array.isArray(p.grid) && p.grid.length > 1 && Array.isArray(p.grid[0]) && p.grid[0].length > 1) return sheet(p);
  const s = vec(p.size, [1, 1, 1]).map((v) => Math.max(0.02, Math.abs(v)));
  switch (p.shape) {
    case 'sphere': { const g = new SphereGeometry(0.5, 40, 28); g.scale(...s); return g; }
    case 'cylinder': { const g = new CylinderGeometry(0.5 * Math.max(0, n(p.top, 1)), 0.5, 1, Math.max(3, Math.min(48, Math.round(n(p.sides, 40))))); g.scale(...s); return g; }
    case 'dome': { const g = new SphereGeometry(0.5, 40, 18, 0, Math.PI * 2, 0, Math.PI / 2); g.scale(s[0], s[1] * 2, s[2]); return g; }
    case 'block': { const g = new CylinderGeometry(0.7071 * Math.max(0.01, n(p.top, 1)), 0.7071, 1, 4); g.rotateY(Math.PI / 4); g.scale(...s); return g; }
    case 'round': return new RoundedBoxGeometry(...s, 4, Math.min(...s) * Math.max(0.05, Math.min(0.49, n(p.radius, 0.25))));
    case 'dodeca': { const g = new DodecahedronGeometry(0.5); g.scale(...s); return g; }
    case 'tetra': { const g = new TetrahedronGeometry(0.6); g.scale(...s); return g; }
    case 'cone': { const g = new ConeGeometry(0.5, 1, 40); g.scale(...s); return g; }
    case 'pyramid': { const g = new ConeGeometry(0.7071, 1, 4); g.rotateY(Math.PI / 4); g.scale(...s); return g; }
    case 'torus': { const g = new TorusGeometry(0.36, 0.14, 22, 60); g.scale(...s); return g; }
    case 'ring': { const g = new TorusGeometry(s[0] / 2, p.width ? n(p.width, 0.05) : 0.012 * Math.max(1, s[0] / 6), p.width ? 18 : 8, 96); if (p.width && Array.isArray(p.size)) g.scale(1, s[1] / s[0], 1); return g; }
    case 'diamond': { const g = new OctahedronGeometry(0.5); g.scale(...s); return g; }
    case 'gem': { const g = new IcosahedronGeometry(0.5); g.scale(...s); return g; }
    case 'capsule': { const g = new CapsuleGeometry(0.25, 0.5, 8, 24); g.scale(...s); return g; }
    default: return new BoxGeometry(...s);
  }
}

function arrow(p) {
  const a = new Vector3(...vec(p.from, [0, 0, 0])); const b = new Vector3(...vec(p.to, [1, 0, 0]));
  const d = b.clone().sub(a); const len = Math.max(0.05, d.length()); const w = Math.max(0.01, n(p.width, 0.05));
  const g = new Group(); const mat = new MeshStandardMaterial({ color: color(p.color), roughness: 0.4 });
  const head = p.shape === 'arrow' ? Math.min(0.3 * len, w * 5) : 0;
  const shaft = new Mesh(new CylinderGeometry(w, w, len - head, 16), mat); shaft.position.y = (len - head) / 2; g.add(shaft);
  if (head) { const tip = new Mesh(new ConeGeometry(w * 2.6, head, 24), mat); tip.position.y = len - head / 2; g.add(tip); }
  g.position.copy(a); g.quaternion.copy(new Quaternion().setFromUnitVectors(new Vector3(0, 1, 0), d.normalize()));
  if (p.label) { const at = new Group(); at.position.y = len; g.add(at); labels.push({ mesh: at, text: String(p.label).slice(0, 40) }); }
  return g;
}

function animate(dt) {
  clock += dt;
  for (const m of movers) {
    const k = clock * m.speed;
    if (m.type === 'spin') { m.pivot.rotation[m.axis] = k * 2; }
    else if (m.type === 'bob') m.pivot.position[m.axis] = m.home[m.axis] + Math.sin(k * 2) * m.size;
    else if (m.type === 'pulse') m.pivot.scale.setScalar(1 + Math.sin(k * 2) * Math.min(0.5, m.size));
    else {
      const o = m.home.clone().sub(m.centre); const axis = new Vector3(+(m.axis === 'x'), +(m.axis === 'y'), +(m.axis === 'z'));
      m.pivot.position.copy(o.applyAxisAngle(axis, k).add(m.centre));
    }
  }
}

function color(c) { return /^#[0-9a-f]{6}$/i.test(c || '') ? c : '#ff6a2b'; }

// one shell per part, so "take it apart" can slide parts without touching their own motion
function outer(inner, p) {
  const o = new Group(); o.add(inner); o.userData = { inner, label: String(p.label || '').toLowerCase(), born: performance.now() }; root.add(o); outers.push(o);
}

// One part far away (or gigantic) would make the camera back off until you see nothing: leave those out.
function strays() {
  const all = outers.map((o) => { const b = new Box3().setFromObject(o); return { o, c: b.getCenter(new Vector3()), r: b.getSize(new Vector3()).length() / 2, empty: b.isEmpty() }; });
  const ok = all.filter((k) => !k.empty && Number.isFinite(k.r + k.c.x + k.c.y + k.c.z)); all.forEach((k) => { k.o.visible = ok.includes(k); });
  const big = Math.max(...ok.map((k) => k.r)); for (let i = ok.length - 1; i >= 0; i--) if (ok[i].r < 0.02 * big) ok.splice(i, 1);      // specks don't decide
  if (ok.length < 2) return;
  for (const m of movers) {        // circling a point where there is nothing: stay put instead
    if (m.type === 'orbit' && !ok.some((k) => k.o.userData.inner !== m.pivot && k.c.distanceTo(new Vector3(...m.around)) < Math.max(1, k.r * 4))) m.type = 'none';
  }
  if (movers.some((m) => m.type === 'orbit')) return;
  const mid = (v) => v.sort((a, b) => a - b)[Math.floor((v.length - 1) / 2)];
  const c = new Vector3(mid(ok.map((k) => k.c.x)), mid(ok.map((k) => k.c.y)), mid(ok.map((k) => k.c.z)));
  ok.forEach((k) => { k.far = k.c.distanceTo(c) + k.r; }); ok.sort((a, b) => a.far - b.far);
  const need = Math.max(1, Math.ceil(ok.length * 0.5));
  for (let i = need; i < ok.length; i++) if (ok[i].far > 20 * Math.max(ok[i - 1].far, 0.05)) { ok.slice(i).forEach((k) => { k.o.visible = false; }); break; }
}

// Is the drawing really on the screen? Looks at its own pixels once, half a second after it appears.
function check() {
  const gl = renderer.getContext(); const w = gl.drawingBufferWidth; const h = gl.drawingBufferHeight; const px = new Uint8Array(w * h * 4);
  gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, px); let k = 0; for (let i = 3; i < px.length; i += 4 * 7) if (px[i] > 20) k++;
  window.featherfall.seen?.({ share: Math.round(k / (px.length / 28) * 1000) / 10, parts: outers.length, hidden: outers.filter((o) => !o.visible).length });
}

let quiet = false;                 // a plain picture: part names appear only when they're being explained
export function show(m, keep) {
  init();
  const was = keep && root ? { x: root.rotation.x, y: root.rotation.y, spin, zoom, size, count: outers.length } : null;
  const t0 = was ? clock : 0;
  close(true);
  root = new Group(); labels = []; movers = []; outers = []; clock = t0;
  if (!was) { burst = burstTo = 0; if (!keep) { shift = { ...shiftTo }; } }
  for (const p of (m.parts || []).slice(0, 420)) {
    if (p.shape === 'arrow' || p.shape === 'line') { const a = arrow(p); outer(a, p); continue; }
    const opacity = Math.max(0.15, Math.min(1, n(p.opacity, 1)));
    const flat = ['box', 'pyramid', 'diamond', 'gem', 'dodeca', 'tetra', 'block'].includes(p.shape) || (p.shape === 'cylinder' && n(p.sides, 40) < 9);
    const look = { metal: [0.28, 0.35], glass: [0.05, 0.1], glow: [0.6, 0], matte: [0.95, 0] }[p.look] || [0.42, 0.12];
    const g = geometry(p);
    const mesh = new Mesh(g, new MeshStandardMaterial({ color: color(p.color), roughness: look[0], metalness: look[1],
      emissive: p.look === 'glow' ? color(p.color) : '#000000', emissiveIntensity: p.look === 'glow' ? 0.75 : 0,
      flatShading: flat && p.shape !== 'box' && p.shape !== 'block', transparent: opacity < 1, opacity, side: DoubleSide }));
    if (flat && p.edges !== false) mesh.add(new LineSegments(new EdgesGeometry(g), new LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.55 })));
    mesh.position.set(...vec(p.at, [0, 0, 0]));
    mesh.rotation.set(...[0, 1, 2].map((i) => ((Number(Array.isArray(p.rot) ? p.rot[i] : 0) || 0) % 360) * Math.PI / 180));
    // a pivot per part, so motion (spin, orbit, bob) never disturbs its position
    const pivot = new Group(); pivot.position.copy(mesh.position); mesh.position.set(0, 0, 0); pivot.add(mesh); outer(pivot, p);
    const mo = p.motion;
    if (mo && ['spin', 'orbit', 'bob', 'pulse'].includes(mo.type)) {
      movers.push({ mesh, pivot, home: null, type: mo.type, axis: ['x', 'y', 'z'].includes(mo.axis) ? mo.axis : 'y',
        speed: Math.max(-12, Math.min(12, n(mo.speed, 1))), size: Math.abs(n(mo.size, 0.3)), rot: mesh.rotation.clone(),
        around: vec(mo.around, [0, 0, 0]) });
    }
    if (p.label) labels.push({ mesh, text: String(p.label).slice(0, 40) });
  }
  if (!root.children.length) return;
  // centre it and scale it to a comfortable size, whatever units the AI used
  strays();
  const box = new Box3(); outers.forEach((o) => { if (o.visible) box.expandByObject(o); }); let c = box.getCenter(new Vector3());
  let r = box.getSize(new Vector3()).length() / 2 || 1;
  const orb = movers.filter((k) => k.type === 'orbit');
  if (orb.length) {               // things that circle: keep the centre in the middle and leave room for the whole path
    c = new Vector3(...orb[orb.length - 1].around);
    r = 0.1;
    outers.forEach((k) => { const b = new Box3().setFromObject(k); if (!b.isEmpty()) r = Math.max(r, b.getCenter(new Vector3()).distanceTo(c) + b.getSize(new Vector3()).length() / 3.4); });
    r *= 1.18;
  }
  const holder = new Group(); outers.forEach((o) => { o.userData.inner.position.sub(c); });
  outers.forEach((o) => { const b = new Box3().setFromObject(o); o.userData.out = b.isEmpty() ? new Vector3() : b.getCenter(new Vector3()); });
  movers.forEach((m) => { m.home = m.pivot.position.clone(); m.centre = new Vector3(...m.around).sub(c); });
  holder.add(root); sizeTo = 2.35 / r; size = was ? was.size : sizeTo; root = holder; root.scale.setScalar(size);
  if (was) { root.rotation.set(was.x, was.y, 0); outers.forEach((o, i) => { if (i < was.count) o.userData.born = -1e9; }); } else root.rotation.set(0.25, -0.5, 0); scene.add(root);
  labelsEl.replaceChildren(...labels.map((l) => { const d = document.createElement('div'); d.textContent = l.text; l.el = d; return d; }));
  if (was) { spin = was.spin; zoom = was.zoom; } else { spin = m.spin === false ? 0 : 0.5; zoom = 1; target = null; }
  quiet = Boolean(m.quiet); focus(m.focus);
  el.classList.add('show'); labelsEl.classList.add('show');
  checkAt = m.spin === false && keep !== true ? 0 : performance.now() + 700;
  resize(); last = performance.now(); raf = requestAnimationFrame(tick);
}

function resize() {
  const s = Math.round(Math.min(innerWidth * 0.5, innerHeight * 0.72));
  for (const e of [el, labelsEl]) { e.style.width = `${s}px`; e.style.height = `${s}px`; }
  renderer.setSize(s, s, false);
}
addEventListener('resize', () => { if (root) resize(); });

function tick(t) {
  const dt = Math.min(0.05, (t - last) / 1000); last = t;
  if (target) {
    root.rotation.y += (target.y - root.rotation.y) * Math.min(1, dt * 7);
    root.rotation.x += (target.x - root.rotation.x) * Math.min(1, dt * 7);
    if (Math.abs(target.y - root.rotation.y) + Math.abs(target.x - root.rotation.x) < 0.004) target = null;
  } else if (!drag) root.rotation.y += spin * dt;
  animate(dt);
  size += (sizeTo - size) * Math.min(1, dt * 7); root.scale.setScalar(size / (1 + burst * 0.75));
  burst += (burstTo - burst) * Math.min(1, dt * 5);
  for (const o of outers) {
    o.position.copy(o.userData.out).multiplyScalar(burst);
    const age = (t - o.userData.born) / 260; if (age < 1.2) o.scale.setScalar(Math.max(0.01, Math.min(1, age)));      // pops into place
  }
  shift.x += (shiftTo.x - shift.x) * Math.min(1, dt * 9); shift.y += (shiftTo.y - shift.y) * Math.min(1, dt * 9); place();
  camera.zoom += (zoom - camera.zoom) * Math.min(1, dt * 8); camera.updateProjectionMatrix();
  renderer.render(scene, camera);
  if (checkAt && t > checkAt) { checkAt = 0; check(); }
  const s = el.clientWidth; const v = new Vector3();
  const put = labels.map((l) => {
    l.mesh.getWorldPosition(v).project(camera);
    l.w = l.w || l.el.offsetWidth / 2 + 4;
    return { l, x: ((v.x + 1) / 2) * s, y: ((1 - v.y) / 2) * s };
  }).sort((a, b) => a.y - b.y);
  put.forEach((a, i) => {          // never on top of each other: slide down until there's room
    for (let k = 0; k < i; k++) { const b = put[k]; if (Math.abs(a.x - b.x) < a.l.w + b.l.w && a.y - b.y < 17) a.y = b.y + 17; }
    a.l.oy = a.l.oy === undefined ? a.y : a.l.oy + (a.y - a.l.oy) * 0.35;
    a.l.el.style.transform = `translate(${a.x}px, ${a.l.oy}px) translate(-50%, -140%)`;
  });
  raf = requestAnimationFrame(tick);
}

function place() {
  for (const e of [el, labelsEl]) e.style.transform = `translate(calc(-50% + ${shift.x.toFixed(1)}px), calc(-50% + ${shift.y.toFixed(1)}px))`;
}
// where: {x, y} = the object's centre, as a fraction of the screen
export function moveTo(where) {
  const s = el.clientWidth * 0.44 * Math.min(1.3, zoom);
  const x = Math.max(s, Math.min(innerWidth - s, where.x * innerWidth)); const y = Math.max(s, Math.min(innerHeight - s, where.y * innerHeight));
  shiftTo = { x: x - innerWidth * 0.5, y: y - innerHeight * 0.45 };
}

// Light up the parts being talked about and dim the rest
export function focus(names) {
  if (!root) return;
  const want = (Array.isArray(names) ? names : names ? [names] : []).map((w) => String(w).toLowerCase());
  const on = (o) => o.userData.label && want.some((w) => o.userData.label.includes(w) || w.includes(o.userData.label));
  const any = outers.some(on);
  for (const o of outers) {
    const lit = !any || on(o);
    o.traverse((k) => {
      if (!k.material) return;
      if (k.userData.op === undefined) { k.userData.op = k.material.opacity; k.userData.tr = k.material.transparent; }
      k.material.opacity = lit ? k.userData.op : k.userData.op * 0.22; k.material.transparent = lit ? k.userData.tr : true; k.material.depthWrite = lit;
      if (k.material.emissive) k.material.emissive.set(any && lit ? k.material.color : 0x000000), k.material.emissiveIntensity = 0.35;
      k.material.needsUpdate = true;
    });
  }
  labels.forEach((l) => { const t = l.text.toLowerCase(); l.el.style.opacity = quiet && !want.length ? 0 : !any || want.some((w) => t.includes(w) || w.includes(t)) ? 1 : 0.2; });
}

export function command(c) {
  if (c.action === 'home') { shiftTo = { x: 0, y: 0 }; if (!root) return; }
  if (!root) return;
  const base = target || { x: root.rotation.x, y: root.rotation.y };
  const go = (dx, dy) => { spin = 0; target = { x: base.x + dx, y: base.y + dy }; };
  switch (c.action) {
    case 'left': go(0, -0.9); break;
    case 'right': go(0, 0.9); break;
    case 'up': go(-0.6, 0); break;
    case 'down': go(0.6, 0); break;
    case 'flip': go(Math.PI, 0); break;
    case 'spin': target = null; spin = 0.9; break;
    case 'stop': target = null; spin = 0; movers = []; break;
    case 'speed': target = null; spin = Math.max(-25, Math.min(25, (spin || 0.5) * (c.by || 2))); movers.forEach((m) => { m.speed = Math.max(-20, Math.min(20, m.speed * (c.by || 2))); }); break;
    case 'view': { const v = { top: [Math.PI / 2, 0], bottom: [-Math.PI / 2, 0], front: [0, 0], back: [0, Math.PI], left: [0, Math.PI / 2], right: [0, -Math.PI / 2] }[c.side]; if (v) { spin = 0; target = { x: v[0], y: v[1] }; } break; }
    case 'bigger': zoom = Math.min(2.4, zoom * 1.35); break;
    case 'smaller': zoom = Math.max(0.35, zoom / 1.35); break;
    case 'unmove': shiftTo = { ...before }; break;
    case 'place': before = { ...shiftTo }; moveTo({ x: c.fx, y: c.fy }); break;
    case 'nudge': before = { ...shiftTo }; shiftTo = { x: shiftTo.x + (c.dx || 0) * innerWidth, y: shiftTo.y + (c.dy || 0) * innerHeight }; break;
    case 'apart': burstTo = 0.9; spin = spin || 0.3; break;
    case 'together': burstTo = 0; break;
    case 'focus': focus(c.names); break;
    case 'color': root.traverse((o) => { if (o.isMesh) o.material.color.set(color(c.color)); }); break;
    default:
  }
}

export function close(keep) {
  cancelAnimationFrame(raf); setOver(false); drag = carrying = null;
  if (root) {
    scene.remove(root);
    root.traverse((o) => { o.geometry?.dispose(); o.material?.dispose(); });
    root = null;
  }
  if (!keep) { shiftTo = { x: 0, y: 0 }; shift = { x: 0, y: 0 }; el.classList.remove('show'); labelsEl.classList.remove('show'); }
}

// The overlay lets clicks through. Only while the mouse is over the object itself do we catch them.
function setOver(v) { if (v !== over) { over = v; window.featherfall.grab(v); document.body.classList.toggle('grab', v); } }
function hit(e) {
  const b = el.getBoundingClientRect();
  return Math.hypot(e.clientX - (b.left + b.width / 2), e.clientY - (b.top + b.height / 2)) < b.width * 0.33 * Math.min(1.4, zoom);
}
addEventListener('mousemove', (e) => {
  if (!root) return;
  if (carrying) {
    shiftTo = { x: shiftTo.x + e.clientX - carrying.x, y: shiftTo.y + e.clientY - carrying.y }; shift = { ...shiftTo };
    carrying = e.buttons ? { x: e.clientX, y: e.clientY } : null;
  } else if (drag) {
    root.rotation.y += (e.clientX - drag.x) * 0.011; root.rotation.x += (e.clientY - drag.y) * 0.011;
    drag = { x: e.clientX, y: e.clientY };
    if (!e.buttons) drag = null;
  } else setOver(hit(e));
});
addEventListener('contextmenu', (e) => { if (root) e.preventDefault(); });
addEventListener('mousedown', (e) => { if (root && hit(e) && (e.button === 2 || e.shiftKey)) { carrying = { x: e.clientX, y: e.clientY }; return; } if (root && hit(e)) { drag = { x: e.clientX, y: e.clientY }; spin = 0; target = null; } });
addEventListener('mouseup', () => { drag = carrying = null; });
addEventListener('wheel', (e) => { if (root && hit(e)) zoom = Math.max(0.35, Math.min(2.4, zoom * (e.deltaY < 0 ? 1.12 : 1 / 1.12))); }, { passive: true });
export function state() { return root ? { x: root.rotation.x, y: root.rotation.y, zoom, spin, over, parts: outers.length, shift: { ...shiftTo }, burst: burstTo, dim: outers.map((o) => { let v = null; o.traverse((k) => { if (v === null && k.material) v = k.material.opacity; }); return v; }), movers: movers.map((m) => m.pivot.position.toArray().concat(m.pivot.rotation.x)) } : null; }
export const hidden = () => outers.filter((o) => !o.visible).length;
