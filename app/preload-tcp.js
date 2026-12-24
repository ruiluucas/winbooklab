'use strict';

const path = require('node:path');
const { contextBridge, ipcRenderer } = require('electron');
const { LeitorSHM } = require('./leitor-shm.js');
const { EscritorCanal, LeitorCanal } = require('./canal-comando.js');

const TIPO_ESTADO = 1;

const NOME = process.env.WBL_SHM || 'winbooklab';
const DIR = '/dev/shm';

const ouvintes = new Set();
const ouvintesFechou = new Set();

let shm = null;
let timerShm = null;

let cmd = null;
let rsp = null;
let timerRsp = null;
let seqId = 0;

const EPOCH = Date.now();
const pendentes = new Map();

function abrirShm(caminho) {
  fecharShm();
  const l = new LeitorSHM(caminho);
  if (!l.abrir()) {
    shm = null;
    return { ok: false, msg: l.stats().erro || 'shm indisponivel' };
  }
  shm = l;

  timerShm = setInterval(() => {
    if (!shm) return;
    const corpo = shm.ler();
    if (!corpo) return;
    for (const cb of ouvintes) {
      try { cb({ tipo: TIPO_ESTADO, corpo }); } catch {  }
    }
  }, 5);
  return { ok: true, msg: 'shm aberta' };
}

function fecharShm() {
  if (timerShm) { clearInterval(timerShm); timerShm = null; }
  if (shm) { shm.fechar(); shm = null; }
}

function fecharShmAnunciando() {
  const tinha = shm !== null;
  fecharShm();
  if (tinha) avisarFechou();
}

function statsShm() {
  return shm ? shm.stats() : { aberta: false };
}

function abrirComando() {
  fecharComando();
  const w = new EscritorCanal(path.join(DIR, `${NOME}.cmd`));
  if (!w.abrir()) return { ok: false, msg: w.erro || 'cmd indisponivel' };
  const l = new LeitorCanal(path.join(DIR, `${NOME}.rsp`));

  l.abrirLeitura();
  cmd = w;
  rsp = l;
  timerRsp = setInterval(() => {
    if (!rsp) return;
    let resp = null;
    try { resp = rsp.ler(); } catch { resp = null; }
    if (!resp) return;
    const p = pendentes.get(resp.id);
    if (!p) return;
    pendentes.delete(resp.id);
    clearTimeout(p.timer);
    p.resolve(resp);
  }, 20);
  return { ok: true, msg: 'comando aberta' };
}

function fecharComando() {
  if (timerRsp) { clearInterval(timerRsp); timerRsp = null; }
  for (const p of pendentes.values()) {
    clearTimeout(p.timer);
    p.resolve({ ok: false, msg: 'canal fechado' });
  }
  pendentes.clear();
  if (cmd) { cmd.fechar(); cmd = null; }
  if (rsp) { rsp.fechar(); rsp = null; }
}

function enviar(obj) {
  if (!cmd) {
    return Promise.resolve({ ok: false, msg: 'canal de comando fechado' });
  }
  seqId += 1;
  const id = seqId;
  if (!cmd.publicar({ ...obj, id, epoch: EPOCH })) {
    return Promise.resolve({ ok: false, msg: cmd.erro || 'falha ao publicar' });
  }
  return new Promise((resolve) => {
    const timer = setTimeout(() => {
      pendentes.delete(id);
      resolve({ ok: false, msg: 'sem resposta do core em 5 s' });
    }, 5000);
    pendentes.set(id, { resolve, timer });
  });
}

function aoReceber(cb) {
  ouvintes.add(cb);
  return () => { ouvintes.delete(cb); };
}

function aoFechar(cb) {
  ouvintesFechou.add(cb);
  return () => { ouvintesFechou.delete(cb); };
}

function avisarFechou() {
  for (const cb of ouvintesFechou) {
    try { cb(); } catch {  }
  }
}

function portaMensagens(_e, porta) {
  porta.onmessage = (ev) => {
    const d = ev.data;
    if (!d || typeof d.tipo !== 'number') return;
    const corpo = d.corpo instanceof Uint8Array ? d.corpo : new Uint8Array(d.corpo);
    for (const cb of ouvintes) {
      try { cb({ tipo: d.tipo, corpo }); } catch {  }
    }
  };
  porta.start();
}

ipcRenderer.on('tcp-porta', portaMensagens);

contextBridge.exposeInMainWorld('tcp', {
  abrir: async () => {
    const s = abrirShm();
    if (s.ok) abrirComando();

    globalThis.__wblPonte = {
      aberta: s.ok,
      msg: s.msg,
      frames: 0,
      ultimo: Date.now(),
    };
    return s;
  },
  fechar: () => { fecharShmAnunciando(); fecharComando(); },
  enviar,
  aoReceber,
  aoFechar,
  TIPO_ESTADO,
});

contextBridge.exposeInMainWorld('shm', {
  abrir: abrirShm,
  fechar: fecharShmAnunciando,
  stats: statsShm,
  abrirComando,
  fecharComando,
});

contextBridge.exposeInMainWorld('tcpPorta', {
  pedir: () => new Promise((resolve) => {
    ipcRenderer.once('tcp-porta', (_e, porta) => resolve(porta));
    ipcRenderer.send('tcp-pedir-porta');
  }),
});

contextBridge.exposeInMainWorld('win', {
  min: () => ipcRenderer.send('win-min'),
  max: () => ipcRenderer.send('win-max'),
  close: () => ipcRenderer.send('win-close'),
  fecharCom: (modo) => ipcRenderer.send('win-close', modo),

  fecharTudo: async () => {
    const r = await ipcRenderer.invoke('stack-fechar-tudo');
    ipcRenderer.send('win-close', 'tudo');
    return r;
  },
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
