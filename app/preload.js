

'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('__WBL_WS_TOKEN__',
  (process.env.WBL_WS_TOKEN || '').trim());

contextBridge.exposeInMainWorld('win', {
  min: () => ipcRenderer.send('win-min'),
  max: () => ipcRenderer.send('win-max'),
  close: () => ipcRenderer.send('win-close'),

  fecharCom: (modo) => ipcRenderer.send('win-close', modo),
  isMax: () => ipcRenderer.invoke('win-is-max'),
  onState: (cb) => {
    const h = (_e, v) => cb(v);
    ipcRenderer.on('win-state', h);
    return () => ipcRenderer.removeListener('win-state', h);
  },
});

contextBridge.exposeInMainWorld('stack', {

  estado: () => ipcRenderer.invoke('stack-estado'),

  subir: (peca) => ipcRenderer.invoke('stack-subir', peca),

  subirTudo: () => ipcRenderer.invoke('stack-subir-tudo'),

  derrubar: (opcoes) => ipcRenderer.invoke('stack-derrubar', opcoes),

  abrirApp: () => ipcRenderer.invoke('stack-abrir-app'),

  arranque: () => ipcRenderer.invoke('stack-arranque'),
});

contextBridge.exposeInMainWorld('replay', {

  dias: () => ipcRenderer.invoke('replay-dias'),

  ler: (dia, arquivo) => ipcRenderer.invoke('replay-ler', dia, arquivo),
});
