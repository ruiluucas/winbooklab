

'use strict';

const { app, BrowserWindow, ipcMain, session, powerSaveBlocker } = require('electron');

app.setName('Win Book Map');
app.setDesktopName('winbooklab.desktop');
if (process.platform === 'linux') app.commandLine.appendSwitch('class', 'winbooklab');
const path = require('path');
const fs = require('fs');
const stack = require('./lib/stack');

const DEV = process.env.WBL_DEV === '1' || process.env.WBL_DEV === 'true';
const PORTA_DEV = Number(process.env.WBL_DEV_PORTA) || 5173;

let win = null;

const temLock = app.requestSingleInstanceLock();
if (!temLock) {
  app.quit();
} else {
  app.on('second-instance', () => {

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

    icon: path.join(__dirname, 'build', 'icon.png'),
    app_id: 'winbooklab',
    frame: false,
    titleBarStyle: 'hidden',
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, 'preload-tcp.js'),
      contextIsolation: true,
      nodeIntegration: false,

      sandbox: false,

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

      win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(
        '<body style="background:#0b0e14;color:#e5484d;font:14px sans-serif;padding:24px">'
        + 'dist/ ausente — rode <b>bun run build</b> antes de abrir o app.</body>',
      ));
    }
  }

  const sendState = () => { if (win && !win.isDestroyed()) win.webContents.send('win-state', win.isMaximized()); };
  win.on('maximize', sendState);
  win.on('unmaximize', sendState);
  return win;
}

ipcMain.on('win-min', () => win && win.minimize());
ipcMain.on('win-max', () => { if (!win) return; win.isMaximized() ? win.unmaximize() : win.maximize(); });

let fecharComo = null;
ipcMain.on('win-close', (_e, modo) => {
  if (modo === 'tudo' || modo === 'app') fecharComo = modo;
  if (win) win.close();
});
ipcMain.handle('win-is-max', () => (win ? win.isMaximized() : false));

ipcMain.handle('stack-estado', () => stack.estado());
ipcMain.handle('stack-subir', async (_e, peca) => {
  const r = await stack.subir(peca);
  return { ...r, estado: await stack.estado() };
});
ipcMain.handle('stack-subir-tudo', () => stack.subirTudo());
ipcMain.handle('stack-derrubar', async (_e, opcoes) => stack.derrubar(opcoes || {}));

// "Fechar tudo": a limpeza roda AQUI, no main, ligada ao próprio handler.
// Quando ela ficava só no before-quit, o close da janela decidia se ela rodava
// — e com a janela fechando por outro caminho (ou com o `estado()` voltando
// antes de `fecharComo` ser lido) o app sumia sem derrubar nada.
ipcMain.handle('stack-fechar-tudo', async () => {
  fecharComo = 'tudo';
  try {
    return await stack.derrubar({ tudo: true });
  } catch (e) {
    return { ok: false, passos: [], erro: String((e && e.message) || e) };
  }
});

ipcMain.handle('stack-abrir-app', () => stack.abrirApp());

ipcMain.handle('stack-arranque', () => stack.subirTudo());

const RAIZ_REPLAY = path.join(__dirname, 'data', 'replay');

ipcMain.handle('replay-ler', async (_e, dia, arquivo) => {
  try {
    if (!/^\d{8}$/.test(String(dia))) return { ok: false, erro: 'dia invalido' };
    if (!/^[A-Za-z0-9_.-]+\.json$/.test(String(arquivo)) || String(arquivo).includes('..')) {
      return { ok: false, erro: 'arquivo invalido' };
    }
    const alvo = path.resolve(RAIZ_REPLAY, dia, arquivo);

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

app.commandLine.appendSwitch('disable-features', 'HardwareMediaKeyHandling');

app.whenReady().then(() => {

  try {
    session.defaultSession.setPermissionRequestHandler((_wc, _perm, cb) => cb(false));
  } catch {  }

  createWindow();
  app.on('activate', () => { if (BrowserWindow.getAllWindows().length === 0) createWindow(); });

  try {
    powerSaveBlocker.start('prevent-app-suspension');
  } catch (e) {

    console.warn('powerSaveBlocker indisponivel:', e && e.message);
  }
});

app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });

let encerrando = false;
app.on('before-quit', (evento) => {
  if (encerrando) return;
  const st = require('./lib/stack');

  const PRAZO_LIMPEZA_MS = fecharComo === 'tudo' ? 45000 : 4000;
  let liberado = false;
  const libera = () => {
    if (liberado) return;
    liberado = true;
    encerrando = true;
    app.quit();
  };

  const trava = setTimeout(() => {
    try { console.warn('[app] limpeza estourou o prazo; fechando assim mesmo'); } catch {  }
    libera();
  }, PRAZO_LIMPEZA_MS);
  if (trava.unref) trava.unref();

  st.estado().then((e) => {
    const temAlgo = Object.values(e || {}).some((p) => p && p.noAr);

    const tudo = fecharComo === 'tudo';
    if (!temAlgo && !tudo) {
      clearTimeout(trava);
      return;
    }
    evento.preventDefault();

    st.derrubar(tudo ? { tudo: true } : { fecharApp: true })
      .catch(() => {  })
      .finally(() => { clearTimeout(trava); libera(); });
  }).catch(() => { clearTimeout(trava);  });
});
