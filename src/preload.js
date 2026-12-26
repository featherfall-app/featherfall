// Safe bridge: the overlay page can only receive drawing commands, nothing else.
const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('featherfall', {
  onCommand: (cb) => ipcRenderer.on('cmd', (_event, cmd) => cb(cmd)),
  grab: (on) => ipcRenderer.send('grab', Boolean(on)),   // catch the mouse only while it's over a 3D object
  press: (label) => ipcRenderer.send('press', String(label)),   // Yes or No in the notch
  place: (r) => ipcRenderer.send('place', r),                   // where the notch is right now
  seen: (r) => ipcRenderer.send('seen', { share: Number(r?.share) || 0, parts: Number(r?.parts) || 0, hidden: Number(r?.hidden) || 0 }),   // is the drawing really visible?
});
