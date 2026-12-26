// The feather: the same one in the notch, as the pointer, and on the key window. Drawn, not a picture, so it can move with the voice.
(() => {
  const DUSK = [[0, '#ffd9b8'], [0.22, '#ffb27a'], [0.46, '#ff7fa6'], [0.72, '#b76be2'], [1, '#8583ff']]; const N = 25;
  const clamp = (v, a, b) => Math.max(a, Math.min(b, v)); const mix = (a, b, t) => a + (b - a) * t;
  // x, y: its middle · rot: 0 lies flat with the quill on the left · len · barb: how far the barbs reach · open: 0..1
  window.drawFeather = function drawFeather(c, { x, y, rot, len, barb, wave, open = 1, t = 0, mood = '', alpha = 1, edge = false }, at = () => 0, loud = 0) {
    c.save(); c.translate(x, y); c.rotate(rot); c.globalAlpha *= alpha; c.lineCap = 'round'; c.lineJoin = 'round';
    const bow = len * 0.045 * (1 - wave); const X = (s) => (s - 0.5) * len; const Y = (s) => -bow * Math.sin(Math.PI * s) * 2;
    const dusk = c.createLinearGradient(-len / 2, 0, len / 2, 0); for (const [s, col] of DUSK) dusk.addColorStop(s, col);
    const from = mix(0.2, 0.09, wave); const lean = mix(0.72, 1.2, wave);                 // angle of the barbs to the spine
    for (const pass of edge ? [-1, 0, 1] : [0, 1]) {
      c.beginPath();
      for (let i = 0; i < N; i++) {
        const u = i / (N - 1); const s = from + (1 - from) * u;
        let w = Math.pow(Math.sin(Math.PI * Math.pow(mix(0.13, 1, u), mix(0.72, 0.86, wave))), mix(0.62, 0.8, wave)); if (!(w > 0)) w = 0;
        let amp = 1;
        if (wave > 0.02) {
          const voice = Math.pow(at(u * 11), 0.8);
          const flow = mood === 'think' ? 0.34 + 0.3 * Math.sin(t * 5.4 - i * 0.5) : 0.15 + 0.05 * Math.sin(t * 2.2 - i * 0.36);
          amp = mix(1, clamp(flow + voice * 1.15, 0.08, 1.12), wave);
        }
        const cut = wave < 0.5 && (i === 8 || i === 15) ? 0.62 : 1;                        // two little gaps, like a real one
        const born = clamp(open * 1.9 - u * 0.9, 0, 1);
        for (const side of [-1, 1]) {
          const L = barb * w * amp * born * cut * (side < 0 ? 1 : 0.88) * (edge ? 1 : 1 + (1 - wave) * loud * 0.42 * Math.sin(t * 17 - i * 0.55)); if (L < 0.25) continue;
          const a = lean + 0.1 * Math.sin(t * 1.7 + i * 0.4) * (1 - wave); const bx = X(s); const by = Y(s);
          c.moveTo(bx, by); c.quadraticCurveTo(bx + Math.cos(a + 0.25) * L * 0.62, by + side * Math.sin(a + 0.25) * L * 0.62, bx + Math.cos(a) * L, by + side * Math.sin(a) * L);
        }
      }
      c.lineWidth = mix(1.55, 2.05, wave);
      if (pass < 0) { c.lineWidth += 2.1; c.strokeStyle = 'rgba(38, 18, 44, 0.72)'; c.stroke(); } else if (pass === 0) { c.strokeStyle = dusk; c.stroke(); } else { const a = c.globalAlpha; c.globalAlpha = a * (edge ? 0.3 : mix(0.62, 0.22 + 0.5 * loud, wave)); c.strokeStyle = '#fff'; c.stroke(); c.globalAlpha = a; }
    }
    c.beginPath(); c.moveTo(X(-0.1), Y(0) + bow * 0.7); c.quadraticCurveTo(X(0.45), -bow * 2.6, X(0.985), Y(1));
    if (edge) { c.lineWidth = 3.6; c.strokeStyle = 'rgba(38, 18, 44, 0.8)'; c.stroke(); }
    c.lineWidth = edge ? 1.7 : mix(1.25, 1.1, wave); c.strokeStyle = '#fff'; c.stroke();
    c.restore();
  };
})();
