// main.js — processo principal do Electron.
//
// O QUE ELE FAZ
//   Abre a janela, carrega o renderer, e — desde o pedido de "abrir tudo pelo
//   dashboard" — ORQUESTRA A STACK: sobe e derruba MT5, ponte RPyC, core e
//   banco a partir de cliques na tela.
//
// O QUE ELE CONTINUA NAO FAZENDO
//   Nao fala com o banco (`pg` nao existe aqui) e nao carrega dado de mercado:
//   livro, candles, estrategia e status continuam chegando pelo WebSocket, do
//   core direto para o renderer. A orquestracao e sobre o PROCESSO, nao sobre o
//   dado.
//
// A REGRA DA ORQUESTRACAO
//   Ele nao reimplementa nada: chama os scripts que ja existem e que ja sao
//   idempotentes (mt5-lab.sh, start_server.sh, docker compose). Toda a logica
//   de "o que esta no ar / o que subir" vive em `lib/stack.js`.
//
// MUDANCA DA MIGRACAO (carga da pagina)
//   WBL_DEV=1 -> http://localhost:5173 (Vite dev, HMR);
//   senao     -> dist/index.html (build), com fallback para renderer/ legado.
'use strict';

const { app, BrowserWindow, ipcMain, session, powerSaveBlocker } = require('electron');

// IDENTIDADE PARA O DESKTOP (Linux/KDE) — roda ANTES de qualquer janela.
// Sem isso o KDE não encontra a .desktop correspondente e agrupa a janela sob
// "Electron": logo do Electron na barra de tarefas e no alt-tab, e o nome
// "electron" no task switcher. O nome tem de bater com o arquivo
// `winbooklab.desktop` (scripts/winbooklab.desktop).
app.setName('Win Book Map');
app.setDesktopName('winbooklab.desktop');
if (process.platform === 'linux') app.commandLine.appendSwitch('class', 'winbooklab');
const path = require('path');
const fs = require('fs');
const stack = require('./lib/stack');

const DEV = process.env.WBL_DEV === '1' || process.env.WBL_DEV === 'true';
const PORTA_DEV = Number(process.env.WBL_DEV_PORTA) || 5173;

// `win` declarada ANTES do bloco de lock: `second-instance` a referencia, e
// `let` tem TDZ — usar antes da linha de declaração estoura em runtime.
let win = null;

// ===========================================================================
// INSTANCIA UNICA (corrigido 02/12/2026)
//
// O BUG: nao havia trava nenhuma. Cada chamada de `app/launch.sh` terminava
// com `exec electron`, entao CADA execucao do launcher abria OUTRA janela.
// `scripts/winbooklab.sh` nao espera o app sair (ele so aguarda o WebSocket
// do core, ate 120 s), entao cliques repetidos deixavam varios launchers
// pendurados — e o app "reabria na cara do usuario" quando uma janela era
// fechada: nao era a mesma janela voltando, era a proxima da fila.
//
// Medido: 5 processos `winbooklab.sh` simultaneos e 3 instancias do Electron.
//
// `requestSingleInstanceLock` resolve na raiz: a segunda instancia NAO abre
// janela, entrega os argumentos para a primeira (via `second-instance`) e
// sai. Sem isto, qualquer correcao no script seria paliativo — o Electron
// precisa recusar a segunda copia sozinho.
//
// `app.quit()` aqui e deliberado e imediato: quem nao tem o lock nao deve
// tocar em disco, banco, Wine nem core.
// ===========================================================================
const temLock = app.requestSingleInstanceLock();
if (!temLock) {
  app.quit();
} else {
  app.on('second-instance', () => {
    // Alguem clicou no icone com o app ja aberto: traz a janela existente
    // para a frente em vez de abrir outra. Restaurar se estava minimizada —
    // sem isto o clique parece "nao fazer nada".
    if (win && !win.isDestroyed()) {
      if (win.isMinimized()) win.restore();
      win.show();
      win.focus();
    }
  });
}

function caminhoRenderer() {
  const dist = path.join(__dirname, 'dist', 'index.html');
  if (fs.existsSync(dist)) return { file: dist };
  const legado = path.join(__dirname, 'renderer', 'index.html');
  if (fs.existsSync(legado)) return { file: legado };
  return { file: null };
}

function createWindow() {
  win = new BrowserWindow({
    width: 1500, height: 1000, minWidth: 1000, minHeight: 680,
    backgroundColor: '#0b0e14',
    title: 'Win Book Map',
    // Ícone da janela E do dock/barra de tarefas. Sem `icon`, o Electron mostra
    // o logo genérico dele (o "app electron" que aparecia no Wayland). O
    // setAppUserModelId/desktopName do app_id abaixo é o que faz o KDE casar a
    // janela com `winbooklab.desktop` — e é de lá que o KDE tira o ícone.
    icon: path.join(__dirname, 'build', 'icon.png'),
    app_id: 'winbooklab',
    frame: false,               // titlebar propria
    titleBarStyle: 'hidden',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      nodeIntegration: false,
      // sandbox: NAO usar. Sem ele o preload continua isolado (contextIsolation),
      // e o bundle de vendor do lightweight-charts carrega normal. Com sandbox
      // ligado o grafico some sem erro no console.
      sandbox: false,
      // BACKGROUND THROTTLING DESLIGADO (02/12/2026).
      //
      //   Sintoma: "se eu deixar o app em segundo plano um pouco, ele para
      //   de atualizar o grafico".
      //
      //   O Chromium ESTRANGULA janelas ocultas por padrao:
      //     - `requestAnimationFrame` PARA de ser chamado (nao roda a 1 Hz,
      //       simplesmente nao roda);
      //     - `setTimeout`/`setInterval` caem para >= 1 s.
      //
      //   O WebSocket continua entregando — `onmessage` nao e estrangulado,
      //   e o store recebe o push normalmente. O que para e o DESENHO: o rAF
      //   do `useCanvas` (Bookmap) e o rAF interno do lightweight-charts
      //   (grafico de candles). Ao voltar para a tela, o primeiro frame
      //   repinta o acumulado — por isso parecia "atualiza quando eu olho".
      //
      //   Desligar o throttle e o que a propria doc do Electron recomenda
      //   para app que mostra dado ao vivo: "set backgroundThrottling to
      //   false if want the page to be rendered as if it were visible".
      //
      //   Custo: a janela oculta passa a gastar o mesmo CPU que visivel. Para
      //   um terminal de tape reading — que precisa estar correto no instante
      //   em que voce volta o olho — e a troca certa. Se algum dia a janela
      //   minimizada virar problema de bateria, o caminho e parar o DESENHO
      //   de proposito (e reaplicar ao focar), nao deixar o Chromium decidir.
      backgroundThrottling: false,
    },
  });

  if (DEV) {
    win.loadURL(`http://localhost:${PORTA_DEV}`);
  } else {
    const { file } = caminhoRenderer();
    if (file) {
      win.loadFile(file);
    } else {
      // Sem dist e sem renderer: mostra o erro na janela em vez de abrir branco.
      win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(
        '<body style="background:#0b0e14;color:#e5484d;font:14px sans-serif;padding:24px">'
        + 'dist/ ausente — rode <b>bun run build</b> antes de abrir o app.</body>',
      ));
    }
  }

  // mantem o estado do botao maximizar sincronizado
  const sendState = () => { if (win && !win.isDestroyed()) win.webContents.send('win-state', win.isMaximized()); };
  win.on('maximize', sendState);
  win.on('unmaximize', sendState);
  return win;
}

// ---------- janela ----------
ipcMain.on('win-min', () => win && win.minimize());
ipcMain.on('win-max', () => { if (!win) return; win.isMaximized() ? win.unmaximize() : win.maximize(); });
// FECHAR COM ESCOLHA (07/12/2026)
//   O card da titlebar pergunta se o operador quer desligar TUDO (containers +
//   MT5 + ponte) ou só a stack do app. A escolha chega aqui ANTES do
//   `win.close()`, e o `before-quit` abaixo a lê.
//
//   'tudo' é o que o dono pediu hoje; o default (sem escolha) continua sendo o
//   comportamento de 04/12 — preservar o MT5 — porque um fechamento por outro
//   caminho (kill, logout, Cmd+Q) não deve matar a sessão da corretora.
let fecharComo = null;
ipcMain.on('win-close', (_e, modo) => {
  if (modo === 'tudo' || modo === 'app') fecharComo = modo;
  if (win) win.close();
});
ipcMain.handle('win-is-max', () => (win ? win.isMaximized() : false));

// ---------- stack (MT5, ponte, core, banco) ----------
// Cada handler devolve { ok, saida } e NUNCA rejeita: uma falha de script tem de
// virar texto na tela, não uma promise rejeitada que o renderer não trata.
ipcMain.handle('stack-estado', () => stack.estado());
ipcMain.handle('stack-subir', async (_e, peca) => {
  const r = await stack.subir(peca);
  return { ...r, estado: await stack.estado() };
});
ipcMain.handle('stack-subir-tudo', () => stack.subirTudo());
ipcMain.handle('stack-derrubar', async (_e, opcoes) => stack.derrubar(opcoes || {}));
// Abrir o app PELO app (dev). Sem isto o painel subia 4 das 5 peças e o app
// continuava sendo a única que exigia clique no desktop.
ipcMain.handle('stack-abrir-app', () => stack.abrirApp());
// ARRANQUE: a janela existe, então o que falta é o core. É a mesma sequência
// do subirTudo, só que disparada pelo boot em vez de por um clique.
ipcMain.handle('stack-arranque', () => stack.subirTudo());

// ---------- replay (leitura de JSON de pesquisa) ----------
// O preload diz que o renderer "nunca ganha acesso a filesystem" — e continua
// valendo. Este handler e a EXCECAO DELIBERADA e ESTREITA: le apenas
// `<app>/data/replay/<DIA>/<arquivo>`, onde DIA casa ^\d{8}$ e arquivo casa
// ^[A-Za-z0-9_.-]+\.json$. Nada de caminho absoluto vindo do renderer, nada de
// `..`, nada fora dessa pasta. Sem isso, seria preciso afrouxar o preload.
// `fs` e `path` ja vem do topo do arquivo (linhas 25-26). Usar `fs.promises`.
const RAIZ_REPLAY = path.join(__dirname, 'data', 'replay');

ipcMain.handle('replay-ler', async (_e, dia, arquivo) => {
  try {
    if (!/^\d{8}$/.test(String(dia))) return { ok: false, erro: 'dia invalido' };
    if (!/^[A-Za-z0-9_.-]+\.json$/.test(String(arquivo)) || String(arquivo).includes('..')) {
      return { ok: false, erro: 'arquivo invalido' };
    }
    const alvo = path.resolve(RAIZ_REPLAY, dia, arquivo);
    // o resolve acima ainda pode escapar via symlink; confere o prefixo
    if (!alvo.startsWith(path.resolve(RAIZ_REPLAY) + path.sep)) {
      return { ok: false, erro: 'fora da raiz' };
    }
    const txt = await fs.promises.readFile(alvo, "utf8");
    return { ok: true, dados: JSON.parse(txt) };
  } catch (e) {
    return { ok: false, erro: String(e && e.message ? e.message : e).slice(0, 200) };
  }
});

ipcMain.handle('replay-dias', async () => {
  try {
    const ent = await fs.promises.readdir(RAIZ_REPLAY, { withFileTypes: true });
    return { ok: true, dias: ent.filter((d) => d.isDirectory() && /^\d{8}$/.test(d.name))
      .map((d) => d.name).sort() };
  } catch {
    return { ok: true, dias: [] };
  }
});

// ---------- permissões ----------

// O renderer tem connect-src ws: na CSP; nada a liberar aqui alem do padrao.
app.commandLine.appendSwitch('disable-features', 'HardwareMediaKeyHandling');

app.whenReady().then(() => {
  // Sessao propria com permissoes negadas por padrao: o app nao precisa de
  // camera, microfone, notificacao nem geolocalizacao.
  try {
    session.defaultSession.setPermissionRequestHandler((_wc, _perm, cb) => cb(false));
  } catch { /* versao sem o handler */ }

  createWindow();
  app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });

  // ─── INIBE SUSPENSÃO ENQUANTO O APP ESTÁ ABERTO (03/12/2026) ────────────
  //   Pedido do dono: "com tampa aberta e WINBOOKMAP DESKTOP ABERTO, fica
  //   sem suspender; com tampa fechada, suspende direto, independente do
  //   app". E só com o app aberto — serviço em segundo plano não segura
  //   a máquina acordada.
  //
  //   POR QUE `powerSaveBlocker` E NÃO `systemd-inhibit`:
  //     o `systemd-inhibit` dentro da sessão exige um processo que sobreviva
  //     ao app — foi o que eu fiz antes e virou serviço de usuário que
  //     segurava a máquina mesmo com o app fechado. O `powerSaveBlocker` do
  //     Electron é um FD preso ao processo: app morre, inibidor morre junto.
  //     Não há daemon, não há sentinela, não há o que "esquecer ligado".
  //
  //   `prevent-app-suspension` inibe SUSPENSÃO (o idle do sistema), não a
  //   tela. `prevent-display-sleep` seria apagar a tela — não é o pedido.
  //
  //   SOBRE A TAMPA: o lid-switch é do systemd-logind/PowerDevil e NÃO
  //   respeita este bloqueio — foi verificado no journal (03/12, 16:10:24:
  //   "Performing sleep operation 'suspend'" com este tipo de inibidor no
  //   ar). Fechar a tampa suspende, que é exatamente o que se quer.
  try {
    powerSaveBlocker.start('prevent-app-suspension');
  } catch (e) {
    // Sem o bloqueio o app funciona; só não segura a máquina acordada.
    // Falhar aqui não pode derrubar a janela que já abriu.
    console.warn('powerSaveBlocker indisponivel:', e && e.message);
  }
});

app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });

/**
 * FECHAR O APP LIMPA O AMBIENTE.
 *
 * Antes: o X caía direto em `app.quit()`. O `wineserver` continuava de pé e
 * RELANÇAVA o `terminal64.exe` a cada ~4 s — o MT5 "abria sozinho" para
 * sempre. Medido em 25/11/2026: PID 857253 → 857473 → 857662 → 857888 → 858188,
 * um novo a cada ciclo; parou quando a scope do app morreu.
 *
 * Agora, ao fechar: derruba core/ponte e encerra o Wine (`wineserver -k`).
 * Se algo falhar, o app fecha mesmo assim — travar a saída do usuário por
 * causa de um `pkill` que voltou 1 seria pior que o bug.
 *
 * O banco NÃO é derrubado: é o TimescaleDB em container, e manter os dados
 * vivos entre sessões é o que permite analisar depois.
 */
let encerrando = false;
app.on('before-quit', (evento) => {
  if (encerrando) return;
  const st = require('./lib/stack');
  // FECHAMENTO À PROVA DE TRAVA (02/12/2026)
  //   O código anterior fazia `preventDefault()` e só chamava `app.quit()` no
  //   `.finally()` da limpeza. Se `estado()` ficasse pendurado (RPC morta,
  //   `docker` travado) o `finally` nunca rodava — e o `preventDefault()` já
  //   tinha CANCELADO o fechamento. Resultado: o X não fecha o app.
  //
  //   Agora há um teto duro: passado o prazo, o app fecha de qualquer jeito.
  //   Limpar o ambiente é desejável; impedir o usuário de sair não é
  //   negociável.
  //
  // O PRAZO ERA 4 s E ISSO MATAVA O "FECHAR TUDO" (07/12/2026 — medido)
  //   O sintoma que o dono relatou: clicava em "Fechar tudo", o app fechava,
  //   e o MT5 continuava de pé.
  //
  //   A causa não estava no `derrubar` — ele está correto e o `matarWine()`
  //   roda `wineserver -k`. O app simplesmente DESISTIA antes:
  //
  //       docker compose stop core db   (container vivo) -> 15.456 ms
  //       PRAZO_LIMPEZA_MS                              ->  4.000 ms
  //
  //   O `setTimeout` chamava `libera()` no meio do `compose stop`, o processo
  //   morria, e os passos seguintes (ponte, mt5, wine) nunca rodavam. O MT5
  //   ficava vivo — e o `wineserver` religava o terminal a cada ~4 s, então
  //   ele aparecia "na cara" na próxima abertura.
  //
  //   Com `tudo` o prazo sobe para 45 s: cinco vezes o `compose stop` medido,
  //   com folga para máquina carregada. O teto continua existindo para o
  //   outro caso (estado pendurado), só que proporcional ao que se pediu.
  const PRAZO_LIMPEZA_MS = fecharComo === 'tudo' ? 45000 : 4000;
  let liberado = false;
  const libera = () => {
    if (liberado) return;
    liberado = true;
    encerrando = true;
    app.quit();
  };

  // Régua de segurança: vale para TODOS os caminhos, inclusive os que não
  // previnem o fechamento (o timer só faz sentido se impedimos).
  const trava = setTimeout(() => {
    try { console.warn('[app] limpeza estourou o prazo; fechando assim mesmo'); } catch { /* sem console */ }
    libera();
  }, PRAZO_LIMPEZA_MS);
  if (trava.unref) trava.unref();

  st.estado().then((e) => {
    const temAlgo = Object.values(e || {}).some((p) => p && p.noAr);
    // "FECHAR TUDO" do card (07/12/2026)
    //   Mesmo sem nada no ar a ordem precisa rodar: o MT5 e a ponte NÃO
    //   aparecem como `noAr` no estado do compose quando o app acabou de
    //   abrir, mas podem estar de pé de uma sessão anterior — e o operador
    //   clicou em "Fechar tudo" justamente para não deixá-los.
    const tudo = fecharComo === 'tudo';
    if (!temAlgo && !tudo) {
      clearTimeout(trava);
      return;                     // nada para limpar: deixa o quit normal
    }
    evento.preventDefault();
    // FECHA A STACK (04/12/2026, revisto em 07/12)
    //   `fecharApp` para o core, o andaime e o banco e PRESERVA mt5 e ponte.
    //   `tudo` (card "Fechar tudo") põe mt5 e ponte na ordem e roda o
    //   `matarWine()`, encerrando o terminal junto.
    //
    //   O default continua sendo preservar o MT5: um fechamento que não veio
    //   do card (kill, logout) não deve matar a sessão da corretora — em
    //   07/12 sete reinícios custaram tempo de captura.
    //
    //   O banco ENTRA em ambos os casos (antes era `comBanco:false`).
    st.derrubar(tudo ? { tudo: true } : { fecharApp: true })
      .catch(() => { /* fecha de qualquer forma */ })
      .finally(() => { clearTimeout(trava); libera(); });
  }).catch(() => { clearTimeout(trava); /* estado falhou: não bloqueia */ });
});
