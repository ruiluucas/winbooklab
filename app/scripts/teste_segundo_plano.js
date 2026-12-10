

import { app, BrowserWindow } from 'electron';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const AQUI = dirname(fileURLToPath(import.meta.url));
const RAIZ_APP = join(AQUI, '..');

function lerThrottling() {
  const fonte = readFileSync(join(RAIZ_APP, 'main.js'), 'utf8');
  const m = fonte.match(/backgroundThrottling:\s*(true|false)/);
  if (!m) return { achado: false, valor: null };
  return { achado: true, valor: m[1] === 'true' };
}

const HTML = `
<!doctype html><html><body><canvas id="c" width="10" height="10"></canvas>
<script>
  window.__frames = 0;
  window.__ticks = 0;
  window.__vis = document.visibilityState;
  function passo() { window.__frames += 1; requestAnimationFrame(passo); }
  requestAnimationFrame(passo);
  setInterval(() => { window.__ticks += 1; }, 100);
  document.addEventListener('visibilitychange', () => {
    window.__vis = document.visibilityState;
  });
</script></body></html>`;

async function conta(win, ms) {
  await win.webContents.executeJavaScript('window.__frames = 0; window.__ticks = 0;');
  await new Promise((r) => setTimeout(r, ms));
  return win.webContents.executeJavaScript(
    '({ frames: window.__frames, ticks: window.__ticks, vis: document.visibilityState, '
    + 'hidden: document.hidden })');
}

async function main() {
  const th = lerThrottling();
  console.log(`backgroundThrottling no main.js: ${th.achado ? th.valor : 'AUSENTE (padrao = true)'}`);

  await app.whenReady();

  const win = new BrowserWindow({
    width: 400,
    height: 300,
    show: true,
    webPreferences: {

      backgroundThrottling: th.achado ? th.valor : undefined,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  await win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(HTML));
  await new Promise((r) => setTimeout(r, 400));

  win.show();
  win.focus();
  const vis = await conta(win, 2000);

  win.hide();
  await new Promise((r) => setTimeout(r, 300));
  const ocu = await conta(win, 2000);

  console.log('');
  console.log(`  VISIVEL  rAF=${vis.frames}  timers100ms=${vis.ticks}  `
    + `vis=${vis.vis} hidden=${vis.hidden}`);
  console.log(`  OCULTA   rAF=${ocu.frames}  timers100ms=${ocu.ticks}  `
    + `vis=${ocu.vis} hidden=${ocu.hidden}`);
  console.log('');

  const rafOk = ocu.frames >= vis.frames * 0.8;
  const honesto = `rAF oculta ${ocu.frames} vs visivel ${vis.frames}`
    + ` (${(vis.frames ? (100 * ocu.frames / vis.frames).toFixed(0) : '?')}%)`;

  if (rafOk) {
    console.log(`APROVADO: ${honesto} — o desenho continua em segundo plano.`);
    process.exitCode = 0;
  } else {
    console.log(`REPROVADO: ${honesto} — o grafico PARA com a janela oculta.`);
    console.log('  Causa: backgroundThrottling ativo. A janela oculta perde o rAF.');
    process.exitCode = 1;
  }

  win.destroy();
  app.quit();
}

main().catch((e) => {
  console.error('erro no teste:', e);
  process.exitCode = 2;
  app.quit();
});
