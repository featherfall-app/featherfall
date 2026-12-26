const $ = (id) => document.getElementById(id);
(async () => {
  chrome.runtime.sendMessage('state', (r) => {
    const on = r && r.on;
    $('state').textContent = on ? 'Connected' : 'Featherfall is not running';
    $('state').className = on ? 'on' : 'off';
  });
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  let host = '';
  try { const u = new URL(tab.url); host = /^https?:$/.test(u.protocol) ? u.hostname : ''; } catch { /* a page of Chrome itself */ }
  if (!host) { $('here').disabled = true; $('site').textContent = 'this page (not possible)'; return; }
  $('site').textContent = host;
  const { off = [] } = await chrome.storage.local.get('off');
  $('here').checked = !off.includes(host);
  $('here').onchange = async () => {
    const { off: now = [] } = await chrome.storage.local.get('off');
    await chrome.storage.local.set({ off: $('here').checked ? now.filter((h) => h !== host) : [...new Set([...now, host])] });
  };
})();
