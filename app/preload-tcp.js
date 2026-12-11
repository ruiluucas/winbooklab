'use strict';

/** Preload único: janela, stack, replay e os canais do core por /dev/shm.
 *
 * SEM SOCKET. Este processo:
 *   - le o estado no anel de /dev/shm/<nome>       (`leitor-shm.js`)
 *   - escreve comandos em /dev/shm/<nome>.cmd      (`canal-comando.js`)
 *   - le a resposta em /dev/shm/<nome>.rsp
 * e repassa os frames prontos ao renderer por IPC.
 *
 * HISTORICO: até 10/12/2026 isto abria um socket TCP 8766. O renderer nunca
 * abriu socket — quem abria era este processo. Com a SHM entregando o mesmo
 * frame, o socket era um segundo canal que só produzia `ECONNREFUSED`
 * quando o core estava parado, escondendo o diagnóstico verdadeiro.
 */

const path = require('node:path');
const { contextBridge, ipcRenderer } = require('electron');
const { LeitorSHM } = require('./leitor-shm.js');
const { EscritorCanal, LeitorCanal } = require('./canal-comando.js');

const TIPO_ESTADO = 1;

const NOME = process.env.WBL_SHM || 'winbooklab';
const DIR = '/dev/shm';

const ouvintes = new Set();
const ouvintesFechou = new Set();

// ─── canal de estado (core -> app) ──────────────────────────────────────
let shm = null;
let timerShm = null;

// ─── canal de comando (app -> core) ─────────────────────────────────────
let cmd = null;
let rsp = null;
let timerRsp = null;
let seqId = 0;
//: epoch do app (ms do arranque). Ver `canal-comando.js`.
const EPOCH = Date.now();
const pendentes = new Map();      // id -> {resolve, timer}

function abrirShm(caminho) {
  fecharShm();
  const l = new LeitorSHM(caminho);
  if (!l.abrir()) {
    shm = null;
    return { ok: false, msg: l.stats().erro || 'shm indisponivel' };
  }
  shm = l;
  // Sondagem curta: a SHM nao avisa quando ha frame novo, entao perguntamos.
  // 5 ms e o intervalo que o canal antigo entregava na pratica por IPC.
  timerShm = setInterval(() => {
    if (!shm) return;
    const corpo = shm.ler();
    if (!corpo) return;
    for (const cb of ouvintes) {
      try { cb({ tipo: TIPO_ESTADO, corpo }); } catch { /* */ }
    }
  }, 5);
  return { ok: true, msg: 'shm aberta' };
}

function fecharShm() {
  if (timerShm) { clearInterval(timerShm); timerShm = null; }
  if (shm) { shm.fechar(); shm = null; }
}

/** Fecha o canal por inteiro anunciando a queda.
 *
 *  `shm.fechar()` só mata o intervalo de sondagem: o renderer continua achando
 *  que está conectado (o estado nunca muda para "desconectado") e a faixa de
 *  aviso nunca aparece. Aqui a queda é anunciada, e o renderer reagenda a
 *  abertura — o mesmo contrato que o socket tinha. */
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
  // `.rsp` e criado pelo core; se ele ainda nao subiu, o leitor devolve
  // `aberta: false` e tentamos de novo no proximo `conectar()` do renderer.
  l.abrirLeitura();
  cmd = w;
  rsp = l;
  timerRsp = setInterval(() => {
    if (!rsp) return;
    let resp = null;
    try { resp = rsp.ler(); } catch { resp = null; }
    if (!resp) return;
    const p = pendentes.get(resp.id);
    if (!p) return;                 // resposta de comando antigo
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

/** Envia um comando e espera o ACK no `.rsp`.

 *  Devolve `Promise<{ok, msg, ...}>` — a MESMA forma que o renderer já
 *  espera de `abrir`/`enviar`. O `id` e o `epoch` sao preenchidos aqui,
 *  nunca pelo renderer: ele é o contador do processo.
 */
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
    try { cb(); } catch { /* um ouvinte não derruba os outros */ }
  }
}

function portaMensagens(_e, porta) {
  porta.onmessage = (ev) => {
    const d = ev.data;
    if (!d || typeof d.tipo !== 'number') return;
    const corpo = d.corpo instanceof Uint8Array ? d.corpo : new Uint8Array(d.corpo);
    for (const cb of ouvintes) {
      try { cb({ tipo: d.tipo, corpo }); } catch { /* */ }
    }
  };
  porta.start();
}

ipcRenderer.on('tcp-porta', portaMensagens);

// ------------------------------------------------------------------------
// `tcp` é a FACHADA do canal SHM. O renderer (`cliente-tcp.ts`) chama
// `abrir/fechar/enviar/aoReceber/aoFechar` e não precisa saber o transporte.
// Renomear a ponte custaria mudar o renderer e os testes dele sem ganho.
// ------------------------------------------------------------------------
contextBridge.exposeInMainWorld('tcp', {
  abrir: async () => {
    const s = abrirShm();
    if (s.ok) abrirComando();
    // O SMOKE PRECISA LER O QUE CHEGOU À PONTE (10/12/2026)
    //   Antes o smoke provava o canal pelo mock WebSocket. Com SHM não há
    //   mock possível: o canal é o arquivo. Isto publica a contagem e o
    //   último estado de abertura para o smoke distinguir "ponte ausente"
    //   de "ponte presente e sem frame".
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

  // Fecha com limpeza esperada, sem depender do before-quit: só fecha a
  // janela depois que o derrubar terminou (ou estourou), para o usuário ver
  // o resultado que importa — container e MT5 fora do ar.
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
