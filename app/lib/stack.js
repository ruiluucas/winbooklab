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

/**
 * Cada peça: rótulo, como se descobre que está no ar, e qual script chamar.
 *
 * CAMINHOS (corrigido 01/12/2026)
 *   Antes: `mt5` chamava ~/.local/bin/mt5-lab.sh (não existe) e `ponte` chamava
 *   ~/Projetos/mt5-bridge/start_server.sh (não existe — nunca foi versionado).
 *   Os dois botões do painel falhavam sempre, e o erro aparecia como "saída de
 *   script", não como caminho errado. Agora tudo vem do repo, com a MESMA
 *   ordem que scripts/start.sh usa: mt5 -> ponte -> andaime -> core.
 */
const PECAS = {
  mt5: {
    rotulo: 'MT5 (Wine)',
    dica: 'Terminal de negociação. Abre a janela no seu display.',
    script: 'python3',
    // `subir` = terminal + ponte (a ponte precisa do terminal vivo).
    subir: ['-m', 'winbookcore.abrir_mt5', 'subir'],
    descer: ['-m', 'winbookcore.abrir_mt5', 'fechar'],
    statusScript: ['-m', 'winbookcore.abrir_mt5', 'status'],
    cwd: path.join(RAIZ, 'core/python'),
    porta: null,              // não abre porta: a presença é o processo
    // `status` sai 0 mesmo com tudo parado (é relatório). Quem diz "no ar" é a
    // primeira linha da saída: "terminal: rodando".
    statusRotulo: /terminal:\s+rodando/,
  },
  ponte: {
    rotulo: 'Ponte RPyC',
    dica: 'Deixa o core ler o MT5. Precisa do MT5 vivo primeiro.',
    script: path.join(RAIZ, 'scripts/start_server.sh'),
    subir: ['18812'],
    descer: null,             // quem derruba é fecharMT5 (wineserver -k)
    statusScript: ['--status'],
    statusRotulo: /ativa/,
    porta: 18812,
    servidor: true,           // roteiro abre a porta e SAI (setsid nohup)
  },
  andaime: {
    rotulo: 'Andaime',
    dica: 'Encaminha a ponte para a rede do compose. Opcional em network_mode host.',
    script: 'python3',
    subir: ['-m', 'winbookcore.abrir_mt5', 'andaime'],
    descer: null,
    statusScript: null,
    cwd: path.join(RAIZ, 'core/python'),
    // FORA do `subirTudo`: em network_mode host o core fala 127.0.0.1:18812
    // direto e o andaime só faz diferença para o core em container (bridge).
    // Deixá-lo na essência fazia o subir-tudo esperar 90 s por uma porta que
    // ninguém usa — e reportar falha com a stack funcionando.
    opcional: true,
    porta: 18813,
    // O default do código é `172.25.0.1:18813`; o teste de porta do painel
    // sonda 127.0.0.1 e nunca fecha. A origem vai explícita no loopback.
    envExtra: { WBL_ANDAIME_ORIGEM: '127.0.0.1:18813' },
    servidor: true,           // não termina: é o próprio forwarder
  },
  core: {
    rotulo: 'Core',
    dica: 'Coletor + estratégia + WebSocket :8765 (docker compose).',
    script: null, subir: null, descer: null, statusScript: null,
    porta: 8765,
  },
  db: {
    rotulo: 'Banco',
    dica: 'TimescaleDB, arquivo morto. O core funciona sem ele.',
    script: null, subir: null, descer: null, statusScript: null,
    porta: 5435,
  },
};

/** true se algo escuta na porta. Não prova saúde, prova presença. */
/**
 * Ambiente para os filhos: DISPLAY e XAUTHORITY da sessão gráfica viva.
 *
 * POR QUE NÃO `process.env` PURO (medido 01/12/2026)
 *   O Electron aparece no desktop sem DISPLAY herdado (Wayland nativo), e o
 *   Wine sem DISPLAY morre com `nodrv_CreateWindow` + exit 69 — sem janela e
 *   sem mensagem. O mesmo vale quando o app é aberto por um launcher que limpou
 *   o ambiente. Então: se DISPLAY falta, procura o X atual; a XAUTHORITY é o
 *   `xauth_*` mais recente do runtime dir do usuário (o nome muda por login).
 */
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
    } catch { /* sem runtime dir: o filho usa o que tiver */ }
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

/** Roda um script. Nunca rejeita: devolve ok=false com o motivo. */
function rodar(script, args = [], timeoutMs = 180000, cwd = undefined, envExtra = undefined) {
  return new Promise((resolve) => {
    execFile(script, args, { timeout: timeoutMs, cwd, env: { ...ambiente(), ...(envExtra || {}) } }, (err, out, errOut) => {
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
 *
 * POR QUE `mt5_unico bash <script>` E NÃO `spawn(script)` (07/12/2026)
 *   `start_server.sh` hoje só sobe com o lock do terminal/ponte na mão
 *   (ver o cabeçalho dele). Chamá-la direto daqui seria um caminho de subida
 *   FORA do ponto único — o mesmo tipo de buraco que deixou 7 terminais em
 *   07/12. `python -m winbookcore.mt5_unico bash <script>` pega o lock,
 *   informa à script que o fd foi herdado e executa. O app continua sendo
 *   cliente puro: não reimplementa lock nenhum.
 */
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
 * Este processo é o Electron? `rodarApp()` só roda com dev:true.
 *
 * POR QUE A TRAVA (01/12/2026)
 *   O painel da stack aparece dentro do app. Um `subirTudo()` feito pelo app
 *   que reabrisse o app daria um segundo Electron, duas janelas e dois consumos
 *   do mesmo WebSocket. Aqui o app já é o resultado.
 */
function dentroDoApp() {
  return !!(process.versions && process.versions.electron);
}

/**
 * Abre/religa o app Electron no host. É o que faltava para "tudo pelo desktop":
 * até agora o app era a única peça que o painel não sabia subir.
 *
 * Se já há um Electron do winbooklab, NÃO abre outro: `app/launch.sh` é o
 * mesmo binário do atalho da área de trabalho (decide X11/Wayland sozinho).
 */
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
  // O servidor agora é `wine .../python.exe .../bridge/server.py -p 18812`.
  // Não existe mais `mt5server.exe` nesta máquina (01/12/2026).
  return new Promise((resolve) => {
    execFile('pkill', ['-f', 'bridge/server.py'], (err) => {
      // pkill sai 1 quando não achou nada — não é erro para nós.
      resolve({ ok: true, saida: err ? 'ponte já estava parada' : 'ponte encerrada' });
    });
  });
}

/** Mata o andaime (forwarder 18813 -> 18812). É `python -m ... andaime`. */
function matarAndaime() {
  return new Promise((resolve) => {
    execFile('pkill', ['-f', 'winbookcore.abrir_mt5 andaime'], (err) => {
      resolve({ ok: true, saida: err ? 'andaime já estava parado' : 'andaime encerrado' });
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
  // PREFIXO DEDICADO (01/12/2026): o Lutris foi aposentado e o MT5 do
  // winbooklab vive em ~/.local/share/mt5/wineprefix, aberto com `wine` puro.
  // O default antigo (/mnt/Data/Windows + GE-Proton) não existe mais: o botão
  // "derrubar" dizia "wine encerrado" sem encerrar nada.
  const prefixo = process.env.WBL_WINE_PREFIX || path.join(CASA, '.local/share/mt5/wineprefix');
  const wine = process.env.WBL_WINE_BIN || 'wine';
  return new Promise((resolve) => {
    // `wine` vem do PATH (o prefixo dedicado usa wine puro, não um binário
    // de GE-Proton). Só recusa quando é caminho absoluto e não existe.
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
      // SAÍDA, NÃO EXIT CODE (01/12/2026)
      //   `abrir_mt5.py status` é relatório: sai 0 com "terminal: fechado".
      //   Ler o código de saída fazia o painel dizer "MT5 no ar" com ele
      //   fechado — o modo de falha mais caro do painel.
      const r = await rodar(p.script, p.statusScript, 15000, p.cwd);
      const linha = (r.saida.split('\n')[0] || '').trim();
      noAr = p.statusRotulo ? p.statusRotulo.test(r.saida) && !p.porta : r.ok;
      if (p.porta) noAr = await portaAberta(p.porta);
      detalhe = linha;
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

/**
 * Sobe o vigia do MT5, uma vez.
 *
 * O vigia (`abrir_mt5.py vigiar`) encerra o Wine quando o terminal morre sem
 * ordem do app — sem ele, fechar o MT5 pelo X faz o `wineserver` religar em
 * ~2 s, para sempre.
 *
 * Guarda o handle para não empilhar processos a cada `subir`: `subirTudo`
 * pode ser chamado várias vezes pela tela.
 */
let _vigiaMt5 = null;
//: Promessa da `subirTudo()` em andamento (ver a trava lá). `null` = livre.
let _subindoTudo = null;

async function iniciarVigiaMt5() {
  // Já vivo? Não empilha. `exitCode === null` = ainda rodando.
  if (_vigiaMt5 && _vigiaMt5.exitCode === null) return { ok: true, jaEstava: true };
  try {
    _vigiaMt5 = spawn('python3',
      ['-m', 'winbookcore.abrir_mt5', 'vigiar'],
      { cwd: path.join(RAIZ, 'core/python'), env: ambiente(),
        detached: true, stdio: 'ignore' });
    _vigiaMt5.unref();          // o app NÃO espera por ele ao sair
    return { ok: true };
  } catch (e) {
    // Vigia é conveniência: nunca impede subir o MT5.
    return { ok: false, saida: `vigia nao iniciou: ${e && e.message}` };
  }
}

/** Sobe UMA peça. Idempotente: se já está no ar, devolve ok com "já no ar". */
async function subir(nome) {
  const p = PECAS[nome];
  if (!p) return { ok: false, saida: `peça desconhecida: ${nome}` };

  // Já está no ar? Não mexe. É o "se tiver aberto, só passa para o próximo".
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
    // Servidor destacado: abre a porta e o processo fica. Espera a porta.
    r = await rodarServidor(p.script, p.subir, p.porta, 90000, p.cwd, p.envExtra);
  } else {
    // `subir` do mt5 abre o terminal E a ponte e ESPERA os dois: 180 s cobre
    // a autenticação do terminal (medido ~15 s) com folga.
    r = await rodar(p.script, p.subir, 180000, p.cwd);
    // VIGIA DE FECHAMENTO MANUAL (02/12/2026)
    //   Fechar o MT5 pelo X mata o `terminal64.exe` mas deixa o `wineserver`
    //   de pé — e ele RELANÇA o terminal em ~2 s, para sempre. O app só
    //   tratava o caminho dele (`derrubar` -> `fechar`, que faz
    //   `wineserver -k`); no fechamento pelo X nada rodava.
    //
    //   O vigia observa o terminal e, quando ele some sem ordem do app,
    //   encerra o Wine. Destacado e com stdio mudo: não bloqueia nem polui.
    if (nome === 'mt5' && r.ok) await iniciarVigiaMt5();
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
  // TRAVA EM PROCESSO (07/12/2026)
  //   Dois cliques em "subir tudo" (ou boot + clique) abriam duas cadeias
  //   concorrentes: cada uma checava "MT5 está no ar?" antes da outra lançar
  //   e as duas lançavam. O lock de arquivo do `mt5_unico` já impede o efeito
  //   (dois terminais); esta trava impede o WORK duplicado e devolve ao
  //   segundo chamador o resultado do primeiro em vez de fingir que subiu.
  if (_subindoTudo) return _subindoTudo;
  _subindoTudo = (async () => {
    for (const nome of ['mt5', 'ponte', 'core']) {
      // `andaime` fica de fora (opcional, ver PECAS.andaime); a célula dele no
      // painel sobe sozinho quando alguém precisar.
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

/**
 * Derruba a stack na ordem inversa.
 *
 * `tudo` (07/12/2026 — pedido do dono: "ao clicar em Fechar, fechar todos os
 *        containers e metatrader junto")
 *   Quando `true`, MT5 e PONTE ENTRAM na ordem (ao contrário de `fecharApp`)
 *   e o `matarWine()` roda dentro do passo `mt5`. É a única opção que deixa a
 *   máquina sem nenhum processo do projeto.
 *
 * `fecharApp` (04/12/2026 — pedido do dono: "ao apertar no exit do app,
 * desligar tudo menos o MT5, que pode sobreviver sem o app")
 *   Quando `true`:
 *     - MT5 e PONTE ficam de pé. O MT5 nasce com `start_new_session=True`
 *       (abrir_mt5.py:184), então não está na árvore do app e sobrevive
 *       sozinho; a ponte sobe junto com ele e sem ela o terminal fica sem a
 *       RPyC que o operador reinicia na mão.
 *     - `matarWine()` NÃO roda. É ele que mata o terminal (`wineserver -k`)
 *       e era o motivo de o MT5 sumir junto com o app.
 *     - O BANCO ENTRA na parada, ao contrário do default. O dono escolheu
 *       "parar core + andaime + ponte + db".
 *
 * `comBanco`
 *   Força o banco na ordem (o `fecharApp` já o inclui).
 */
async function derrubar(opcoes = {}) {
  const passos = [];
  let ordem;

  if (opcoes.tudo) {
    // ORDEM DO DONO (07/12/2026): "ao clicar em Fechar, fechar todos os
    // containers e metatrader junto".
    //
    // Diferença de `fecharApp`: aquele PRESERVA mt5 e ponte (o terminal
    // sobrevive ao app desde 04/12). Aqui o operador confirmou no card que
    // quer desligar TUDO — então mt5 e ponte entram na ordem e o
    // `matarWine()` roda por dentro do passo `mt5`.
    //
    // Ordem inversa da subida (o que depende dos outros cai primeiro):
    // core -> andaime -> db -> ponte -> mt5. A PONTE cai antes do MT5 porque
    // é ela que segura a conexão RPyC; matar o terminal antes deixaria
    // sockets em CLOSE-WAIT do lado Wine, que foi medido em 07/12 (77 presos
    // sobreviventes ao kill da ponte).
    ordem = ['core', 'andaime', 'db', 'ponte', 'mt5'];
  } else if (opcoes.fecharApp) {
    // Ordem padrão de fechar o app: core, andaime, db. MT5 e ponte ficam.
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

  // ÚLTIMO passo: encerrar o Wine. Sem isto o `wineserver` fica de pé e
  // relança o terminal64 a cada ~4 s — medido em 25/11, PID novo a cada
  // ciclo, para sempre. `matarPonte()` sozinho não resolve: testado, o
  // terminal sobreviveu com a ponte morta.
  //
  // NÃO no fechamento do app: lá o MT5 DEVE sobreviver.
  if (!opcoes.fecharApp && opcoes.comWine !== false) {
    passos.push({ peca: 'wine', ...(await matarWine()) });
  }
  return { ok: true, passos, estado: await estado() };
}

module.exports = { PECAS, estado, subir, subirTudo, derrubar, abrirApp, rodar, compose, portaAberta, ambiente };
