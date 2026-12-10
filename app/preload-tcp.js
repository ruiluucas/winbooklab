'use strict';

/** Preload único: janela, stack, replay e o canal TCP do core.
 *
 * O renderer não abre socket: quem abre é este processo (main/preload) e
 * repassa os frames prontos por IPC. O framing (4 B tamanho + 1 B tipo) já
 * foi retirado aqui; o renderer recebe {tipo, corpo}.
 */

const net = require('node:net');
const { contextBridge, ipcRenderer } = require('electron');
const { LeitorSHM } = require('./leitor-shm.js');

const CAB = 5;
const TIPO_ESTADO = 1;
const TIPO_ACK = 2;
const TIPO_HELLO = 5;

let sock = null;
let resto = Buffer.alloc(0);
const ouvintes = new Set();

function extrair() {
  while (resto.length >= CAB) {
    const n = resto.readUInt32BE(0);
    const tipo = resto.readUInt8(4);
    if (resto.length < CAB + n) return;
    const corpo = resto.subarray(CAB, CAB + n);
    resto = resto.subarray(CAB + n);
    if (tipo === TIPO_HELLO) continue;
    const copia = new Uint8Array(corpo);
    for (const cb of ouvintes) {
      try { cb({ tipo, corpo: copia }) } catch { /* um ouvinte não derruba os outros */ }
    }
  }
}

function abrir(host, porta, token) {
  fechar();
  resto = Buffer.alloc(0);

  return new Promise((resolve) => {
    const s = net.createConnection({ host, port: porta });
    sock = s;
    let resolvido = false;
    const terminar = (ok, msg) => {
      if (resolvido) return;
      resolvido = true;
      resolve({ ok, msg: msg || '' });
    };

    s.once('connect', () => { s.write('T' + (token || '') + '\n'); });
    s.on('data', (d) => {
      resto = Buffer.concat([resto, d]);
      extrair();
      terminar(true, 'conectado');
    });
    s.on('error', (e) => terminar(false, String(e.message || e)));
    s.on('close', () => {
      // Depois de entregar a conexão, o close não muda a Promise: ele tem de
      // avisar o renderer, que agenda a reconexão. Sem isto a tela fica
      // parada com a última mid que chegou.
      const eraAtual = sock === s
      terminar(false, 'fechado')
      if (eraAtual) {
        sock = null
        avisarFechou()
      }
    });
    s.setTimeout(5000, () => { s.destroy(); terminar(false, 'timeout'); });
  });
}

function fechar() {
  if (sock) {
    try { sock.destroy(); } catch { /* */ }
    sock = null;
  }
}

function enviar(obj) {
  if (!sock || sock.destroyed) return false;
  const corpo = Buffer.from(JSON.stringify(obj), 'utf8');
  const cab = Buffer.alloc(CAB);
  cab.writeUInt32BE(corpo.length, 0);
  cab.writeUInt8(TIPO_ACK, 4);
  try { sock.write(Buffer.concat([cab, corpo])); return true; } catch { return false; }
}

function aoReceber(cb) {
  ouvintes.add(cb);
  return () => { ouvintes.delete(cb) };
}

// ---- canal por memoria compartilhada ----------------------------------
// O core escreve o mesmo frame protobuf do TCP em /dev/shm. Ler daqui nao
// depende de socket: se a SHM estiver viva, o app recebe igual.
let shm = null;
let timerShm = null;
let shmFalhas = 0;

function abrirShm(caminho) {
  fecharShm();
  const l = new LeitorSHM(caminho);
  if (!l.abrir()) {
    shm = null;
    return { ok: false, msg: l.stats().erro || 'shm indisponivel' };
  }
  shm = l;
  shmFalhas = 0;
  // Sondagem curta: a SHM nao avisa quando ha frame novo, entao perguntamos.
  timerShm = setInterval(() => {
    if (!shm) return;
    const corpo = shm.ler();
    if (corpo) {
      for (const cb of ouvintes) {
        try { cb({ tipo: TIPO_ESTADO, corpo }) } catch { /* */ }
      }
      shmFalhas = 0;
    }
  }, 5);
  return { ok: true, msg: 'shm aberta' };
}

function fecharShm() {
  if (timerShm) { clearInterval(timerShm); timerShm = null }
  if (shm) { shm.fechar(); shm = null }
}

function statsShm() {
  return shm ? shm.stats() : { aberta: false };
}

const ouvintesFechou = new Set();

function aoFechar(cb) {
  ouvintesFechou.add(cb);
  return () => { ouvintesFechou.delete(cb) };
}

function avisarFechou() {
  for (const cb of ouvintesFechou) {
    try { cb() } catch { /* um ouvinte não derruba os outros */ }
  }
}

function portaMensagens(_e, porta) {
  porta.onmessage = (ev) => {
    const d = ev.data;
    if (!d || typeof d.tipo !== 'number') return;
    const corpo = d.corpo instanceof Uint8Array ? d.corpo : new Uint8Array(d.corpo);
    for (const cb of ouvintes) {
      try { cb({ tipo: d.tipo, corpo }) } catch { /* */ }
    }
  };
  porta.start();
}

ipcRenderer.on('tcp-porta', portaMensagens);
contextBridge.exposeInMainWorld('tcp', { abrir, fechar, enviar, aoReceber, aoFechar, TIPO_ESTADO });
contextBridge.exposeInMainWorld('shm', { abrir: abrirShm, fechar: fecharShm, stats: statsShm });

contextBridge.exposeInMainWorld('tcpPorta', {
  pedir: () => new Promise((resolve) => {
    ipcRenderer.once('tcp-porta', (_e, porta) => resolve(porta));
    ipcRenderer.send('tcp-pedir-porta');
  }),
});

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
