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

const { app, BrowserWindow, ipcMain, session } = require('electron');
const path = require('path');
const fs = require('fs');
const stack = require('./lib/stack');

const DEV = process.env.WBL_DEV === '1' || process.env.WBL_DEV === 'true';
const PORTA_DEV = Number(process.env.WBL_DEV_PORTA) || 5173;

let win = null;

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
    title: 'WIN Book Lab',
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
        + 'dist/ ausente — rode <b>npm run build</b> antes de abrir o app.</body>',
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
ipcMain.on('win-close', () => win && win.close());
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
  // Só vale a pena se algo do stack está no ar; sem isto o fechamento de um
  // app já limpo pagaria 2 s de espera à toa.
  st.estado().then((e) => {
    // `estado()` devolve { core: {noAr,...}, ponte: {...}, ... } — não
    // `{pecas: [...]}`. Ler a chave errada deixava o fechamento sempre
    // "vazio" e a limpeza nunca rodava.
    const temAlgo = Object.values(e || {}).some((p) => p && p.noAr);
    if (!temAlgo) return;
    evento.preventDefault();
    encerrando = true;
    st.derrubar({ comBanco: false })
      .catch(() => { /* fecha de qualquer forma */ })
      .finally(() => app.quit());
  }).catch(() => { /* estado falhou: não bloqueia o fechamento */ });
});
