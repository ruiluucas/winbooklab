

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
    dica: 'Coletor + estratégia; publica estado em /dev/shm/winbooklab (docker compose).',
    script: null, subir: null, descer: null, statusScript: null,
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

/** Le o estado do core pelo canal que o app usa: o anel em /dev/shm.
 *
 * Antes esta sonda abria um WebSocket em :8765 e depois um TCP em :8766 — as
 * duas portas saíram quando o canal virou SHM. Resultado: o painel marcava o
 * core como "down" com o core UP coletando (porta fechada = down, na régua
 * antiga). Agora o veredito é o canal real: um frame novo em /dev/shm conta
 * como no ar mesmo sem porta nenhuma escutando.
 */
/** Caminho do anel do core. O core nomeia o arquivo por WBL_SHM
 *  (docker-compose); WBL_SHM_PATH sobrescreve para teste. */
function caminhoShm() {
  if (process.env.WBL_SHM_PATH) return process.env.WBL_SHM_PATH;
  return `/dev/shm/${process.env.WBL_SHM || 'winbooklab'}`;
}

const IDADE_MAX_SHM_MS = Number(process.env.WBL_SHM_IDADE_MAX_MS) || 15000;

/** mtime do SHM: o core reescreve o anel a cada ciclo, então mtime parado =
 *  core parado. */
function idadeShmMs(caminho) {
  try {
    return Date.now() - require('fs').statSync(caminho).mtimeMs;
  } catch {
    return Infinity;
  }
}

async function sondaCore(timeoutMs = 3000) {
  const { LeitorSHM } = require('../leitor-shm.js');
  const caminho = caminhoShm();
  const shm = new LeitorSHM(caminho);
  if (shm.abrir()) {
    const fim = Date.now() + timeoutMs;
    const sleeper = new Int32Array(new SharedArrayBuffer(4));
    while (Date.now() < fim) {
      const corpo = shm.ler();
      if (corpo) {
        shm.fechar();
        return await decodificarEstado(corpo);
      }
      Atomics.wait(sleeper, 0, 0, 20);
    }
    shm.fechar();
    return null;
  }
  return null;
}

/** Extrai os poucos campos que o painel mostra, sem depender do gerado.
 *
 * O gerado é ESM (`import`). `require()` dele num processo CommonJS levanta
 * ERR_REQUIRE_ESM, o `catch` abaixo devolvia `null` e a sonda dizia "canal
 * aberto, mas não responde" com o core saudável — pílula amarela sem causa
 * real. Por isso: `import()` dinâmico, cacheado no módulo.
 */
let _gerado = null;
async function carregarGerado() {
  if (!_gerado) {
    const caminho = path.join(__dirname, '..', 'src', 'nucleo', 'gerado', 'winbook.js');
    const url = require('node:url').pathToFileURL(caminho).href;
    _gerado = import(url);
  }
  return _gerado;
}

async function decodificarEstado(corpo) {
  try {
    const { winbook } = await carregarGerado();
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

  // O core não é conferido só por porta: desde que o canal virou SHM, o core
  // saudável não abre porta nenhuma — a régua de porta declarava "down" um
  // core UP (o botão "subir o que falta" tentava subir o que já estava).
  // A condição NÃO depende de `PECAS.core.porta`: a chave saiu com o TCP e,
  // com ela, o SHM deixava de ser checado (test_stack_estado.py pegou).
  if (!PECAS.core.porta || !(await portaAberta(PECAS.core.porta))) {
    const caminho = caminhoShm();
    const idade = idadeShmMs(caminho);
    if (idade <= IDADE_MAX_SHM_MS) {
      out.core.noAr = true;
      out.core.detalhe = `SHM atualizado há ${Math.round(idade / 1000)}s`;
    }
  }

  if (out.core.noAr) {
    const d = await sondaCore();
    if (!d) {
      out.core.degradada = true;
      out.core.detalhe = 'canal aberto, mas não responde';
    } else if (!d.ponte) {
      out.core.degradada = true;
      out.core.detalhe = `no ar, sem MT5${d.ponte_erro ? ` (${d.ponte_erro})` : ''}`;
    } else {
      out.core.detalhe = `SHM · mid ${d.mid ?? '—'}`;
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
  // O core pode estar no ar sem porta: o canal é SHM. Sem esta checagem ele
  // caía no `portaAberta` da espera e voltava "não abriu a porta" — subindo um
  // container que já estava de pé.
  if (nome === 'core') {
    const caminho = caminhoShm();
    if (idadeShmMs(caminho) <= IDADE_MAX_SHM_MS) {
      return { ok: true, saida: `${p.rotulo} já no ar (SHM)`, jaEstava: true };
    }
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

  if (p.porta && nome !== 'core') {
    const abriu = await esperarPorta(p.porta, 20000);
    return { ok: abriu, saida: abriu ? `${p.rotulo} no ar` : `${p.rotulo} não abriu a porta` };
  }
  if (nome === 'core') {
    // Espera o canal, não a porta: o core publica por SHM.
    const caminho = caminhoShm();
    const limite = Date.now() + 30000;
    while (Date.now() < limite) {
      if (idadeShmMs(caminho) <= IDADE_MAX_SHM_MS) {
        return { ok: true, saida: `${p.rotulo} no ar (SHM)` };
      }
      await new Promise((r2) => setTimeout(r2, 500));
    }
    return { ok: false, saida: `${p.rotulo} subiu mas não publicou no SHM em 30s` };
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
