

'use strict';

const { execFile, spawn } = require('child_process');
const net = require('net');
const path = require('path');

const CASA = process.env.HOME || '/home/rui';
const RAIZ = process.env.WBL_RAIZ || path.join(CASA, 'Projetos/winbooklab');

const PECAS = {
  mt5: {
    rotulo: 'MT5 (Wine)',
    dica: 'Terminal de negociação. Abre a janela no seu display.',
    script: 'python3',

    subir: ['-m', 'winbookcore.abrir_mt5', 'subir'],
    descer: ['-m', 'winbookcore.abrir_mt5', 'fechar'],
    statusScript: ['-m', 'winbookcore.abrir_mt5', 'status'],
    cwd: path.join(RAIZ, 'core/python'),
    porta: null,

    statusRotulo: /terminal:\s+rodando/,
  },
  ponte: {
    rotulo: 'Ponte RPyC',
    dica: 'Deixa o core ler o MT5. Precisa do MT5 vivo primeiro.',
    script: path.join(RAIZ, 'scripts/start_server.sh'),
    subir: ['18812'],
    descer: null,
    statusScript: ['--status'],
    statusRotulo: /ativa/,
    porta: 18812,
    servidor: true,
  },
  andaime: {
    rotulo: 'Andaime',
    dica: 'Encaminha a ponte para a rede do compose. Opcional em network_mode host.',
    script: 'python3',
    subir: ['-m', 'winbookcore.abrir_mt5', 'andaime'],
    descer: null,
    statusScript: null,
    cwd: path.join(RAIZ, 'core/python'),

    opcional: true,
    porta: 18813,

    envExtra: { WBL_ANDAIME_ORIGEM: '127.0.0.1:18813' },
    servidor: true,
  },
  core: {
    rotulo: 'Core',
    dica: 'Coletor + estratégia + canal TCP :8766 e SHM (docker compose).',
    script: null, subir: null, descer: null, statusScript: null,
    porta: 8766,
  },
  db: {
    rotulo: 'Banco',
    dica: 'TimescaleDB, arquivo morto. O core funciona sem ele.',
    script: null, subir: null, descer: null, statusScript: null,
    porta: 5435,
  },
};

function ambiente() {
  const env = { ...process.env };
  if (!env.DISPLAY) {
    if (require('fs').existsSync('/tmp/.X11-unix/X0')) env.DISPLAY = ':0';
    else if (require('fs').existsSync('/tmp/.X11-unix/X1')) env.DISPLAY = ':1';
  }
  if (!env.XAUTHORITY) {
    try {
      const dir = `/run/user/${process.getuid ? process.getuid() : 1000}`;
      const fs = require('fs');
      const cands = fs.readdirSync(dir).filter((n) => n.startsWith('xauth_'))
        .map((n) => path.join(dir, n));
      if (cands.length) {
        cands.sort((a, b) => fs.statSync(b).mtimeMs - fs.statSync(a).mtimeMs);
        env.XAUTHORITY = cands[0];
      }
    } catch {  }
  }
  if (!env.WINEPREFIX) env.WINEPREFIX = path.join(CASA, '.local/share/mt5/wineprefix');
  return env;
}

function portaAberta(porta, host = '127.0.0.1') {
  return new Promise((resolve) => {
    const s = new net.Socket();
    const fim = (r) => { s.destroy(); resolve(r); };
    s.setTimeout(700);
    s.once('connect', () => fim(true));
    s.once('timeout', () => fim(false));
    s.once('error', () => fim(false));
    s.connect(porta, host);
  });
}

function rodar(script, args = [], timeoutMs = 180000, cwd = undefined, envExtra = undefined) {
  return new Promise((resolve) => {
    execFile(script, args, { timeout: timeoutMs, cwd, env: { ...ambiente(), ...(envExtra || {}) } }, (err, out, errOut) => {
      const saida = `${out || ''}${errOut || ''}`.trim();
      if (err) { resolve({ ok: false, saida: saida || err.message }); return; }
      resolve({ ok: true, saida });
    });
  });
}

function rodarServidor(script, args, porta, timeoutMs = 90000, cwd = undefined, envExtra = undefined) {
  return new Promise((resolve) => {
    const filho = spawn('python3',
      ['-m', 'winbookcore.mt5_unico', 'bash', script, ...args],
      { env: { ...ambiente(), ...(envExtra || {}) }, cwd: path.join(RAIZ, 'core/python'), detached: true, stdio: 'ignore' });
    filho.unref();
    let saida = '';
    const limite = Date.now() + timeoutMs;
    const tique = async () => {
      if (await portaAberta(porta)) { resolve({ ok: true, saida: `ponte no ar em :${porta}` }); return; }
      if (Date.now() > limite) {
        resolve({ ok: false, saida: saida || `porta ${porta} não abriu em ${Math.round(timeoutMs / 1000)}s` });
        return;
      }
      setTimeout(() => { void tique(); }, 500);
    };
    filho.on('error', (e) => resolve({ ok: false, saida: e.message }));
    void tique();
  });
}

function compose(args, timeoutMs = 240000) {
  return new Promise((resolve) => {
    execFile('docker', ['compose', ...args], { cwd: RAIZ, timeout: timeoutMs, env: process.env },
      (err, out, errOut) => {
        const saida = `${out || ''}${errOut || ''}`.trim();
        resolve(err ? { ok: false, saida: saida || err.message } : { ok: true, saida });
      });
  });
}

async function esperarPorta(porta, ms = 4000) {
  const limite = Date.now() + ms;
  while (Date.now() < limite) {
    if (await portaAberta(porta)) return true;
    await new Promise((r) => setTimeout(r, 250));
  }
  return false;
}

function dentroDoApp() {
  return !!(process.versions && process.versions.electron);
}

function abrirApp() {
  if (dentroDoApp()) {
    return Promise.resolve({ ok: true, saida: 'app já é esta janela' });
  }
  return new Promise((resolve) => {
    const launch = path.join(RAIZ, 'app/launch.sh');
    if (!require('fs').existsSync(launch)) {
      resolve({ ok: false, saida: `app/launch.sh não encontrado em ${launch}` });
      return;
    }
    execFile('bash', ['-lc', 'pgrep -f "winbooklab/node_modules/electron" || exec ./launch.sh'],
      { cwd: path.join(RAIZ, 'app'), env: ambiente(), timeout: 60000, detached: true },
      (err, out) => {
        if (err) { resolve({ ok: false, saida: err.message }); return; }
        const ja = String(out || '').trim();
        resolve({ ok: true, saida: ja ? 'app já estava aberto' : 'app aberto' });
      });
  });
}

function matarPonte() {

  return new Promise((resolve) => {
    execFile('pkill', ['-f', 'bridge/server.py'], (err) => {

      resolve({ ok: true, saida: err ? 'ponte já estava parada' : 'ponte encerrada' });
    });
  });
}

function matarAndaime() {
  return new Promise((resolve) => {
    execFile('pkill', ['-f', 'winbookcore.abrir_mt5 andaime'], (err) => {
      resolve({ ok: true, saida: err ? 'andaime já estava parado' : 'andaime encerrado' });
    });
  });
}

function matarWine() {

  const prefixo = process.env.WBL_WINE_PREFIX || path.join(CASA, '.local/share/mt5/wineprefix');
  const wine = process.env.WBL_WINE_BIN || 'wine';
  return new Promise((resolve) => {

    if (path.isAbsolute(wine) && !require('fs').existsSync(wine)) {
      resolve({ ok: true, saida: 'wine não encontrado: nada a encerrar' });
      return;
    }
    execFile(wine, ['wineserver', '-k'], { env: { ...process.env, WINEPREFIX: prefixo } },
      (err) => resolve({
        ok: true,
        saida: err ? 'wineserver já estava parado' : 'wine encerrado',
      }));
  });
}

/** Le o estado do core pelo canal que o app usa: SHM, senao TCP.
 *
 * Antes esta sonda abria um WebSocket em :8765 — porta que deixou de existir
 * quando o canal virou TCP/SHM. Resultado: o painel marcava o core como
 * degradado com o core saudavel.
 */
async function sondaCore(porta = 8766, timeoutMs = 3000) {
  const { LeitorSHM } = require('./leitor-shm.js');
  const shm = new LeitorSHM(process.env.WBL_SHM_PATH || '/dev/shm/winbooklab');
  if (shm.abrir()) {
    const fim = Date.now() + timeoutMs;
    const sleeper = new Int32Array(new SharedArrayBuffer(4));
    while (Date.now() < fim) {
      const corpo = shm.ler();
      if (corpo) {
        shm.fechar();
        return decodificarEstado(corpo);
      }
      Atomics.wait(sleeper, 0, 0, 20);
    }
    shm.fechar();
    return null;
  }
  return sondaTcp(porta, timeoutMs);
}

/** Mesmo framing do canal: [u32 tamanho][u8 tipo][corpo], tipo 1 = estado. */
function sondaTcp(porta, timeoutMs) {
  const net = require('node:net');
  return new Promise((resolve) => {
    const s = net.createConnection({ host: '127.0.0.1', port: porta });
    let buf = Buffer.alloc(0);
    let fim = false;
    const encerra = (r) => {
      if (fim) return;
      fim = true;
      try { s.destroy() } catch { /* */ }
      resolve(r);
    };
    const t = setTimeout(() => encerra(null), timeoutMs);
    s.once('connect', () => {
      const tok = (process.env.WBL_WS_TOKEN || '').trim();
      if (tok) s.write('T' + tok + '\n');
    });
    s.on('error', () => { clearTimeout(t); encerra(null) });
    s.on('data', (d) => {
      buf = Buffer.concat([buf, d]);
      while (buf.length >= 5) {
        const n = buf.readUInt32BE(0);
        const tipo = buf.readUInt8(4);
        if (buf.length < 5 + n) return;
        const corpo = buf.subarray(5, 5 + n);
        buf = buf.subarray(5 + n);
        if (tipo !== 1) continue;
        clearTimeout(t);
        encerra(decodificarEstado(corpo));
        return;
      }
    });
  });
}

/** Extrai os poucos campos que o painel mostra, sem depender do gerado. */
function decodificarEstado(corpo) {
  try {
    const { winbook } = require('../src/nucleo/gerado/winbook.js');
    const env = winbook.v1.Envelope.decode(new Uint8Array(corpo));
    const e = env.estado;
    if (!e) return null;
    const num = (v) => (v && typeof v.toNumber === 'function' ? v.toNumber() : Number(v ?? 0));
    return {
      mid: e.mid ?? null,
      ponte: e.ponte === true,
      ponte_erro: e.ponte_erro ?? null,
      coleta: e.coleta ? { n_tick: num(e.coleta.n_tick), n_snap: num(e.coleta.n_snap) } : null,
    };
  } catch {
    return null;
  }
}

async function estado() {
  const out = {};
  for (const [nome, p] of Object.entries(PECAS)) {
    let noAr = false;
    let detalhe = '';
    if (p.porta) {
      noAr = await portaAberta(p.porta);
      detalhe = noAr ? `:${p.porta}` : `porta ${p.porta} fechada`;
    } else if (p.statusScript) {

      const r = await rodar(p.script, p.statusScript, 15000, p.cwd);
      const linha = (r.saida.split('\n')[0] || '').trim();
      noAr = p.statusRotulo ? p.statusRotulo.test(r.saida) && !p.porta : r.ok;
      if (p.porta) noAr = await portaAberta(p.porta);
      detalhe = linha;
    }
    out[nome] = { rotulo: p.rotulo, dica: p.dica, noAr, detalhe, porta: p.porta, degradada: false };
  }

  if (out.core.noAr) {
    const d = await sondaCore();
    if (!d) {
      out.core.degradada = true;
      out.core.detalhe = 'porta aberta, mas não responde';
    } else if (!d.ponte) {
      out.core.degradada = true;
      out.core.detalhe = `no ar, sem MT5${d.ponte_erro ? ` (${d.ponte_erro})` : ''}`;
    } else {
      out.core.detalhe = `:${out.core.porta} · mid ${d.mid ?? '—'}`;
    }
  }
  return out;
}

let _vigiaMt5 = null;

let _subindoTudo = null;

async function iniciarVigiaMt5() {

  if (_vigiaMt5 && _vigiaMt5.exitCode === null) return { ok: true, jaEstava: true };
  try {
    _vigiaMt5 = spawn('python3',
      ['-m', 'winbookcore.abrir_mt5', 'vigiar'],
      { cwd: path.join(RAIZ, 'core/python'), env: ambiente(),
        detached: true, stdio: 'ignore' });
    _vigiaMt5.unref();
    return { ok: true };
  } catch (e) {

    return { ok: false, saida: `vigia nao iniciou: ${e && e.message}` };
  }
}

async function subir(nome) {
  const p = PECAS[nome];
  if (!p) return { ok: false, saida: `peça desconhecida: ${nome}` };

  if (p.porta) {
    if (await portaAberta(p.porta)) return { ok: true, saida: `${p.rotulo} já no ar`, jaEstava: true };
  } else if (p.statusScript) {
    const s = await rodar(p.script, p.statusScript, 15000, p.cwd);
    const vivo = p.statusRotulo ? p.statusRotulo.test(s.saida) : s.ok;
    if (vivo) return { ok: true, saida: `${p.rotulo} já no ar`, jaEstava: true };
  }

  let r;
  if (nome === 'core' || nome === 'db') {
    r = await compose(['up', '-d', nome === 'core' ? 'core' : 'db']);
  } else if (p.servidor && p.porta) {

    r = await rodarServidor(p.script, p.subir, p.porta, 90000, p.cwd, p.envExtra);
  } else {

    r = await rodar(p.script, p.subir, 180000, p.cwd);

    if (nome === 'mt5' && r.ok) await iniciarVigiaMt5();
  }
  if (!r.ok) return r;

  if (p.porta) {
    const abriu = await esperarPorta(p.porta, 20000);
    return { ok: abriu, saida: abriu ? `${p.rotulo} no ar` : `${p.rotulo} não abriu a porta` };
  }
  return { ok: true, saida: r.saida || `${p.rotulo} iniciado` };
}

async function subirTudo() {
  const passos = [];

  if (_subindoTudo) return _subindoTudo;
  _subindoTudo = (async () => {
    for (const nome of ['mt5', 'ponte', 'core']) {

      const r = await subir(nome);
      passos.push({ peca: nome, ...r });
      if (!r.ok) break;
    }
    return { ok: passos.every((x) => x.ok), passos, estado: await estado() };
  })();
  try {
    return await _subindoTudo;
  } finally {
    _subindoTudo = null;
  }
}

async function derrubar(opcoes = {}) {
  const passos = [];
  let ordem;

  if (opcoes.tudo) {

    ordem = ['core', 'andaime', 'db', 'ponte', 'mt5'];
  } else if (opcoes.fecharApp) {

    ordem = ['core', 'andaime', 'db'];
  } else if (opcoes.comBanco) {
    ordem = ['core', 'db', 'andaime', 'ponte', 'mt5'];
  } else {
    ordem = ['core', 'andaime', 'ponte', 'mt5'];
  }

  for (const nome of ordem) {
    const p = PECAS[nome];
    let r;
    if (nome === 'core' || nome === 'db') {
      r = await compose(['stop', nome]);
    } else if (nome === 'andaime') {
      r = await matarAndaime();
    } else if (nome === 'ponte') {
      r = await matarPonte();
    } else if (p.descer) {
      r = await rodar(p.script, p.descer, 60000, p.cwd);
    } else {
      passos.push({ peca: nome, ok: true, saida: `${p.rotulo}: sem stop próprio` });
      continue;
    }
    passos.push({ peca: nome, ...r });
  }

  if (!opcoes.fecharApp && opcoes.comWine !== false) {
    passos.push({ peca: 'wine', ...(await matarWine()) });
  }
  return { ok: true, passos, estado: await estado() };
}

module.exports = { PECAS, estado, subir, subirTudo, derrubar, abrirApp, rodar, compose, portaAberta, ambiente };
