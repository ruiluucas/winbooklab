// teste_segundo_plano.js — o rAF continua rodando com a janela oculta?
//
// POR QUE (02/12/2026): "se eu ficar um pouco com o app em segundo plano ele
// para de atualizar o grafico".
//
//   O Chromium estrangula janelas ocultas por padrao: `requestAnimationFrame`
//   para de ser chamado e timers caem para >= 1 s. O WebSocket NAO e
//   estrangulado, entao o dado continua chegando ao store — o que para e o
//   DESENHO (rAF do `useCanvas` e o interno do lightweight-charts).
//
// O QUE ESTE TESTE MEDE, NO ELECTRON REAL
//   1. Abre uma janela com a MESMA webPreferences do app (`main.js`), lida
//      do proprio arquivo — nao uma copia que pode divergir.
//   2. Conta `requestAnimationFrame` durante 2 s com a janela visivel.
//   3. Esconde a janela (`win.hide()`, equivalente a minimizar/segundo plano)
//      e conta de novo por 2 s.
//   4. Reporta a taxa nos dois estados.
//
//   Numero que importa: `oculta` tem de ficar perto de `visivel`. Se cair
//   para 0, o desenho para e o sintoma volta.
//
// COMO RODA
//   xvfb-run -a electron scripts/teste_segundo_plano.js
//   (precisa de display; em CI use xvfb)
import { app, BrowserWindow } from 'electron';
import { readFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const AQUI = dirname(fileURLToPath(import.meta.url));
const RAIZ_APP = join(AQUI, '..');

/** Le `backgroundThrottling` do main.js real. Mock copiado mente. */
function lerThrottling() {
  const fonte = readFileSync(join(RAIZ_APP, 'main.js'), 'utf8');
  const m = fonte.match(/backgroundThrottling:\s*(true|false)/);
  if (!m) return { achado: false, valor: null };
  return { achado: true, valor: m[1] === 'true' };
}

/** HTML minimo: conta rAF e publica em `window.__frames`. */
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
      // Mesmo valor do app. Se o main.js nao declara, `undefined` reproduz
      // exatamente o comportamento que o usuario viu.
      backgroundThrottling: th.achado ? th.valor : undefined,
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: false,
    },
  });

  await win.loadURL('data:text/html;charset=utf-8,' + encodeURIComponent(HTML));
  await new Promise((r) => setTimeout(r, 400));

  // --- VISIVEL ---
  win.show();
  win.focus();
  const vis = await conta(win, 2000);

  // --- OCULTA (simula "app em segundo plano") ---
  //   `hide()` e o equivalente mais forte de minimizar/ir para tras. Se o
  //   throttle nao estiver desligado, aqui o rAF para.
  win.hide();
  await new Promise((r) => setTimeout(r, 300));
  const ocu = await conta(win, 2000);

  console.log('');
  console.log(`  VISIVEL  rAF=${vis.frames}  timers100ms=${vis.ticks}  `
    + `vis=${vis.vis} hidden=${vis.hidden}`);
  console.log(`  OCULTA   rAF=${ocu.frames}  timers100ms=${ocu.ticks}  `
    + `vis=${ocu.vis} hidden=${ocu.hidden}`);
  console.log('');

  // rAF a ~60 Hz em 2 s = ~120 quadros. Aceitamos 20% de folga.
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
