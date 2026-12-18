const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('rs', {
  engine: args => ipcRenderer.invoke('engine', args),
  info: () => ipcRenderer.invoke('info'),
  pick: o => ipcRenderer.invoke('pick', o),
  writeTemp: t => ipcRenderer.invoke('writeTemp', t),
  reveal: p => ipcRenderer.invoke('reveal', p),
  exists: p => ipcRenderer.invoke('exists', p),
  listdir: p => ipcRenderer.invoke('listdir', p),
  thumb: (f, t) => ipcRenderer.invoke('thumb', f, t),
  strip: (f, s) => ipcRenderer.invoke('strip', f, s),
  saveKey: k => ipcRenderer.invoke('key:save', k),
  testKey: () => ipcRenderer.invoke('key:test'),
  getSettings: () => ipcRenderer.invoke('settings:get'),
  setSettings: s => ipcRenderer.invoke('settings:set', s),
  captionStudio: dir => ipcRenderer.invoke('captionStudio', dir),
  onLog: fn => ipcRenderer.on('log', (e, l) => fn(l)),
  media: p => 'media://file' + p.split('/').map(encodeURIComponent).join('/'),
});
