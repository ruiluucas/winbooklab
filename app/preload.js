// preload.js — a unica ponte entre o renderer e o Electron.
//
// Existe para os controles da janela (minimizar, maximizar, fechar), que o
// renderer nao consegue fazer sozinho com contextIsolation. NAO existe IPC de
// dado: livro, candles, estrategia e status chegam pelo WebSocket, direto do
// core para o renderer.
'use strict';

const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('win', {
  min: () => ipcRenderer.send('win-min'),
  max: () => ipcRenderer.send('win-max'),
  close: () => ipcRenderer.send('win-close'),
  isMax: () => ipcRenderer.invoke('win-is-max'),
  onState: (cb) => {
    const h = (_e, v) => cb(v);
    ipcRenderer.on('win-state', h);
    return () => ipcRenderer.removeListener('win-state', h);
  },
});
