// The window for the AI keys. It only collects them: the brain tests them with the company they belong to and puts them
// into Windows' password store. Nothing is kept here.
(() => {
  const $ = (id) => document.getElementById(id); const form = $('form'); const save = $('save'); const boxes = [...form.querySelectorAll('input')];
  const note = (name, text, cls = '') => { const n = $(`n-${name}`); n.textContent = text; n.className = `note ${cls}`; const b = boxes.find((x) => x.name === name); b.classList.toggle('good', cls === 'good'); b.classList.toggle('bad', cls === 'bad'); };
  const c = $('logo').getContext('2d'); c.scale(2, 2); window.drawFeather(c, { x: 45, y: 43, rot: -0.95, len: 74, barb: 14.5, wave: 0, t: 0.6 });
  document.querySelectorAll('.get').forEach((b) => b.addEventListener('click', () => window.setup.link(b.dataset.link)));
  $('later').addEventListener('click', () => window.setup.later());
  form.addEventListener('submit', (e) => {
    e.preventDefault(); const keys = Object.fromEntries(boxes.filter((b) => b.value.trim()).map((b) => [b.name, b.value.trim()]));
    if (!Object.keys(keys).length) { if (boxes[0].dataset.have) window.setup.later(); else { note('ANTHROPIC_API_KEY', 'Paste your Claude key here first.', 'bad'); boxes[0].focus(); } return; }
    save.disabled = true; save.textContent = 'Testing…'; Object.keys(keys).forEach((k) => note(k, 'Asking if it works…')); window.setup.save(keys);
  });
  window.setup.on((m) => {
    if (m.have) for (const b of boxes) if (m.have.includes(b.name)) { b.dataset.have = '1'; b.placeholder = 'saved already'; note(b.name, 'There is a key. Paste a new one to replace it.', 'good'); }
    if (m.name) { note(m.name, m.ok ? 'Works.' : m.why, m.ok ? 'good' : 'bad'); if (m.ok) { const b = boxes.find((x) => x.name === m.name); b.value = ''; b.dataset.have = '1'; b.placeholder = 'saved'; } }
    if (m.finished) { save.disabled = Boolean(m.ok); save.textContent = m.ok ? 'Starting…' : 'Try again'; }
  });
  boxes[0].focus();
})();
