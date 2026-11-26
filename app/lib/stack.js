// stack.js — estado das peças da stack e como subir/derrubar cada uma.
//
// POR QUE ESTE ARQUIVO EXISTE
//   O main.js era, de propósito, um cliente puro: sem `child_process`, sem shell.
//   Isso mudou por pedido explícito — o dashboard agora liga tudo. Para o main
//   não virar depósito de `spawn`, TODA a regra de stack vive aqui: quais peças
//   existem, como se descobre se estão no ar, e qual script chamar.
//
// CommonJS de propósito: o main process NÃO passa pelo Vite. Nascer em .ts
// exigiria um passo de build que o launch.sh teria de conhecer — e o app ficaria
// impossível de abrir se o build falhasse.
//
// REGRA QUE NÃO SE DOBRA
//   O app NUNCA reimplementa o que o shell já faz. Ele só chama os scripts que
//   existem e que já são idempotentes ("MT5 já rodando", "já parado").
//   Reimplementar a detecção aqui seria a segunda verdade esperando divergir.
//
// ORDEM DA SUBIDA (importa)
//   mt5 -> ponte -> core. O core lê a ponte; a ponte precisa do MT5 vivo.
//   Subir fora de ordem não dá erro claro: dá "desconectado" para sempre.
'use strict';

const { execFile, spawn } = require('child_process');
const net = require('net');
const path = require('path');

const CASA = process.env.HOME || '/home/rui';
const RAIZ = process.env.WBL_RAIZ || path.join(CASA, 'Projetos/winbooklab');

/** Cada peça: rótulo, como se descobre que está no ar, o script, a porta. */
const PECAS = {
  mt5: {
    rotulo: 'MT5 (Wine)',
    dica: 'Terminal de negociação. Abre janela no seu display.',
    script: path.join(CASA, '.local/bin/mt5-lab.sh'),
    subir: ['start'],
    descer: ['stop'],
    statusScript: ['status'], // exit 0 = rodando
    porta: null,              // não abre porta: a presença é o processo
  },
  ponte: {
    rotulo: 'Ponte RPyC',
    dica: 'Deixa o core falar com o MT5. Precisa do MT5 vivo primeiro.',
    script: path.join(CASA, 'Projetos/mt5-bridge/start_server.sh'),
    subir: [],
    descer: 'pkill',          // matarPonte(): NÃO morre junto com o MT5
    statusScript: null,
    porta: 18812,
    // `exec wine mt5server.exe`: o processo É o servidor e nunca termina.
    servidor: true,
  },
  core: {
    rotulo: 'Core',
    dica: 'Coletor + estratégia + WebSocket :8765 (docker compose).',
    script: null,
    subir: null,
    descer: null,
    statusScript: null,
    porta: 8765,
  },
  db: {
    rotulo: 'Banco',
    dica: 'TimescaleDB, arquivo morto. O core funciona sem ele.',
    script: null,
    subir: null,
    descer: null,
    statusScript: null,
    porta: 5435,
  },
};

/** true se algo escuta na porta. Não prova saúde, prova presença. */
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

/** Roda um script. Nunca rejeita: devolve ok=false com o motivo. */
function rodar(script, args = [], timeoutMs = 180000) {
  return new Promise((resolve) => {
    execFile(script, args, { timeout: timeoutMs, env: process.env }, (err, out, errOut) => {
      const saida = `${out || ''}${errOut || ''}`.trim();
      if (err) { resolve({ ok: false, saida: saida || err.message }); return; }
      resolve({ ok: true, saida });
    });
  });
}

/**
 * Roda um script que NÃO termina (servidor em primeiro plano) e resolve quando
 * a porta dele abre — ou quando o prazo estoura.
 *
 * POR QUE NÃO `rodar()` AQUI
 *   `start_server.sh` termina com `exec wine mt5server.exe ...`: o processo é o
 *   servidor e nunca sai. Chamar `rodar()` nele esperava 180 s de timeout e
 *   devolvia ok=false — com a ponte NO AR. O retorno mentia sobre o resultado,
 *   que é o pior tipo de bug: o serviço funciona e a tela diz que falhou.
 */
function rodarServidor(script, args, porta, timeoutMs = 90000) {
  return new Promise((resolve) => {
    const filho = spawn(script, args, { env: process.env, detached: true, stdio: 'ignore' });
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

/** `docker compose <args>` na raiz do projeto. */
function compose(args, timeoutMs = 240000) {
  return new Promise((resolve) => {
    execFile('docker', ['compose', ...args], { cwd: RAIZ, timeout: timeoutMs, env: process.env },
      (err, out, errOut) => {
        const saida = `${out || ''}${errOut || ''}`.trim();
        resolve(err ? { ok: false, saida: saida || err.message } : { ok: true, saida });
      });
  });
}

/** Espera a porta abrir até `ms`. */
async function esperarPorta(porta, ms = 4000) {
  const limite = Date.now() + ms;
  while (Date.now() < limite) {
    if (await portaAberta(porta)) return true;
    await new Promise((r) => setTimeout(r, 250));
  }
  return false;
}

/**
 * Mata o mt5server.exe da ponte.
 *
 * POR QUE ISSO É NECESSÁRIO
 *   A ponte é lançada com `spawn(detached)`, então ela NÃO morre quando o MT5
 *   fecha — e `start_server.sh` não tem `stop`. Medido: depois de derrubar, a
 *   porta 18812 continuava escutando com o MT5 já fechado, e o painel dizia
 *   "ponte no ar" mentindo. Servidor órfão é pior que servidor nenhum: ocupa a
 *   porta e faz a próxima subida achar que já está tudo pronto.
 */
function matarPonte() {
  return new Promise((resolve) => {
    execFile('pkill', ['-f', 'mt5server\\.exe'], (err) => {
      // pkill sai 1 quando não achou nada — não é erro para nós.
      resolve({ ok: true, saida: err ? 'ponte já estava parada' : 'ponte encerrada' });
    });
  });
}

/**
 * Encerra o Wine do prefixo do MT5 (`wineserver -k`).
 *
 * POR QUE ISSO EXISTE (medido em 25/11/2026)
 *   Fechar o app pelo X só fazia `app.quit()`: o `wineserver` ficava de pé e
 *   RELANÇAVA o `terminal64.exe` a cada ~4 s, para sempre. Provado matando o
 *   terminal e amostrando o PID: 857253 → 857473 → 857662 → 857888 → 858188,
 *   um novo a cada 4 s. Quando a scope do app morreu, parou sozinho.
 *
 *   Matar SÓ a ponte não bastava: testado, o terminal sobreviveu com o mesmo
 *   PID. É o wineserver que mantém o prefixo vivo.
 *
 * O prefixo é o mesmo que o `start_server.sh` lê do processo do terminal —
 * aqui não temos como ler, então usamos a env `WBL_WINE_PREFIX` e, na falta
 * dela, o prefixo que o próprio stack exporta ao subir a ponte.
 */
function matarWine() {
  const prefixo = process.env.WBL_WINE_PREFIX || '/mnt/Data/Windows';
  const wine = process.env.WBL_WINE_BIN
    || '/mnt/Data/Jogos/Steam/compatibilitytools.d/GE-Proton11-12-x86_64/files/bin/wine';
  return new Promise((resolve) => {
    if (!require('fs').existsSync(wine)) {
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

/** Estado de cada peça, na ordem da subida. */
/**
 * Estado de cada peça.
 *
 * DUAS PERGUNTAS DIFERENTES, e o painel precisa das duas:
 *   - "a peça está no ar?"      -> porta aberta / processo vivo
 *   - "a peça está FUNCIONANDO?" -> o core responde de verdade
 *
 * Medido em 19/11: o painel mostrava "4/4 no ar" com o core incapaz de ler o
 * MT5 (`ponte: false`, `mid: null`, bookmap NaN). Porta aberta só prova que o
 * processo subiu — não que ele faz o trabalho. Por isso a peça pode reportar
 * `noAr: true` E `degradada: true` com o motivo.
 *
 * O core é checado pela MESMA ferramenta que o operador usa: um WebSocket curto.
 * Se ele abre e manda frame, o core fala; se o frame tem `ponte: false`, o
 * problema é a peça seguinte (MT5/ponte), e o painel diz qual.
 */
async function sondaCore(porta = 8765, timeoutMs = 3000) {
  return new Promise((resolve) => {
    const { WebSocket } = globalThis;
    if (!WebSocket) { resolve(null); return; }
    let vivo = true;
    const fim = (r) => { if (!vivo) return; vivo = false; try { ws.close(); } catch {} resolve(r); };
    let ws;
    try { ws = new WebSocket(`ws://127.0.0.1:${porta}`); } catch { resolve(null); return; }
    const t = setTimeout(() => fim(null), timeoutMs);
    ws.onopen = () => { /* abriu; espera o frame */ };
    ws.onerror = () => { clearTimeout(t); fim(null); };
    ws.onmessage = (ev) => {
      clearTimeout(t);
      try { fim(JSON.parse(String(ev.data)).dados); } catch { fim(null); }
    };
  });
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
      const r = await rodar(p.script, p.statusScript, 15000);
      noAr = r.ok;
      detalhe = r.saida.split('\n')[0] || '';
    }
    out[nome] = { rotulo: p.rotulo, dica: p.dica, noAr, detalhe, porta: p.porta, degradada: false };
  }

  // O core escuta, mas está lendo? Só o frame responde.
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

/** Sobe UMA peça. Idempotente: se já está no ar, devolve ok com "já no ar". */
async function subir(nome) {
  const p = PECAS[nome];
  if (!p) return { ok: false, saida: `peça desconhecida: ${nome}` };

  // Já está no ar? Não mexe. É o "se tiver aberto, só passa para o próximo".
  if (p.porta) {
    if (await portaAberta(p.porta)) return { ok: true, saida: `${p.rotulo} já no ar`, jaEstava: true };
  } else if (p.statusScript) {
    const s = await rodar(p.script, p.statusScript, 15000);
    if (s.ok) return { ok: true, saida: `${p.rotulo} já no ar`, jaEstava: true };
  }

  let r;
  if (nome === 'core' || nome === 'db') {
    r = await compose(['up', '-d', nome === 'core' ? 'core' : 'db']);
  } else if (p.servidor && p.porta) {
    // Servidor em primeiro plano: solta destacado e espera a porta subir.
    r = await rodarServidor(p.script, p.subir, p.porta);
  } else {
    r = await rodar(p.script, p.subir, 180000);
  }
  if (!r.ok) return r;

  if (p.porta) {
    const abriu = await esperarPorta(p.porta, 20000);
    return { ok: abriu, saida: abriu ? `${p.rotulo} no ar` : `${p.rotulo} não abriu a porta` };
  }
  return { ok: true, saida: r.saida || `${p.rotulo} iniciado` };
}

/** Sobe TODAS na ordem, pulando as que já estão no ar. Para no primeiro erro. */
async function subirTudo() {
  const passos = [];
  for (const nome of ['mt5', 'ponte', 'core']) {
    const r = await subir(nome);
    passos.push({ peca: nome, ...r });
    if (!r.ok) break;
  }
  return { ok: passos.every((x) => x.ok), passos, estado: await estado() };
}

/** Derruba a stack na ordem inversa. Não derruba o banco por padrão. */
async function derrubar(opcoes = {}) {
  const passos = [];
  const ordem = opcoes.comBanco ? ['core', 'db', 'ponte', 'mt5'] : ['core', 'ponte', 'mt5'];
  for (const nome of ordem) {
    const p = PECAS[nome];
    let r;
    if (nome === 'core' || nome === 'db') {
      r = await compose(['stop', nome]);
    } else if (nome === 'ponte') {
      r = await matarPonte();
    } else if (p.descer) {
      r = await rodar(p.script, p.descer, 60000);
    } else {
      passos.push({ peca: nome, ok: true, saida: `${p.rotulo}: sem stop próprio` });
      continue;
    }
    passos.push({ peca: nome, ...r });
  }
  // ÚLTIMO passo: encerrar o Wine. Sem isto o `wineserver` fica de pé e
  // relança o terminal64 a cada ~4 s — medido em 25/11, PID novo a cada
  // ciclo, para sempre. `matarPonte()` sozinho não resolve: testado, o
  // terminal sobreviveu com a ponte morta.
  if (opcoes.comWine !== false) {
    passos.push({ peca: 'wine', ...(await matarWine()) });
  }
  return { ok: true, passos, estado: await estado() };
}

module.exports = { PECAS, estado, subir, subirTudo, derrubar, rodar, compose, portaAberta };
