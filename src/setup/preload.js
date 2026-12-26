// Safe bridge for the key window: it can hand over keys, open three known pages, and hear the results.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('setup', {
  save: (keys) => ipcRenderer.send('setup-save', keys),
  later: () => ipcRenderer.send('setup-later'),
  link: (which) => ipcRenderer.send('setup-link', String(which)),
  on: (cb) => ipcRenderer.on('setup', (_e, m) => cb(m)),
});
