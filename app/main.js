// main.js — processo principal do Electron.
//
// O QUE ELE NAO FAZ (de proposito)
//   Nao abre MT5, nao sobe ponte, nao chama psql, nao orquestra container. Tudo
//   isso vive no core (Docker Compose). O app e um cliente: abre a janela, carrega
//   o renderer e deixa o renderer falar WebSocket direto com o core em
//   127.0.0.1:8765 (porta mapeada do container).
//
//   Por isso este arquivo nao tem `pg`, nao tem `child_process` e nao tem IPC de
//   dado: as unicas mensagens que passam por aqui sao os controles da janela.
'use strict';

const { app, BrowserWindow, ipcMain, session } = require('electron');
const path = require('path');

let win = null;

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
      // e o bundle de vendor do lightweight-charts (UMD de 194 KB) carrega normal.
      // Com sandbox ligado, o escopo global do renderer muda e o vendor fica
      // invisivel para os <script> da pagina — o grafico some sem erro no console.
      sandbox: false,
    },
  });
  win.loadFile(path.join(__dirname, 'renderer', 'index.html'));

  // mantem o estado do botao maximizar sincronizado
  const sendState = () => { if (win && !win.isDestroyed()) win.webContents.send('win-state', win.isMaximized()); };
  win.on('maximize', sendState);
  win.on('unmaximize', sendState);
  return win;
}

// ---------- janela (unica IPC existente) ----------
ipcMain.on('win-min', () => win && win.minimize());
ipcMain.on('win-max', () => { if (!win) return; win.isMaximized() ? win.unmaximize() : win.maximize(); });
ipcMain.on('win-close', () => win && win.close());
ipcMain.handle('win-is-max', () => (win ? win.isMaximized() : false));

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
