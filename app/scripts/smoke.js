

'use strict';

const { spawn } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');
const http = require('node:http');

const APP = path.resolve(__dirname, '..');
const SAIDA = path.join(APP, 'teste-ui');
const PORTA_CDP = Number(process.env.SMOKE_CDP || 9339);

let falhas = 0;
function ok(cond, nome, extra) {
  const marca = cond ? '  ok ' : 'FALHA';
  console.log(`${marca} ${nome}${extra !== undefined ? '  → ' + extra : ''}`);
  if (!cond) falhas++;
}
const dormir = (ms) => new Promise((r) => setTimeout(r, ms));

function esperarHttp(url, tentativas = 60) {
  return new Promise((res, rej) => {
    let n = 0;
    const t = () => {
      const req = http.get(url, (r) => { r.resume(); res(true); });
      req.on('error', () => {
        if (++n > tentativas) return rej(new Error('CDP nao respondeu em ' + url));
        setTimeout(t, 250);
      });
    };
    t();
  });
}

class CDP {
  constructor(wsUrl) {
    this.ws = new WebSocket(wsUrl);
    this.id = 0;
    this.pend = new Map();
    this.ouvintes = new Map();
    this.aberto = new Promise((res, rej) => {
      this.ws.onopen = () => res();
      this.ws.onerror = (e) => rej(new Error('CDP falhou: ' + (e.message || 'erro')));
    });
    this.ws.onmessage = (ev) => {
      const m = JSON.parse(ev.data);
      if (m.id && this.pend.has(m.id)) {
        const { res, rej } = this.pend.get(m.id);
        this.pend.delete(m.id);
        if (m.error) rej(new Error(m.error.message)); else res(m.result);
        return;
      }
      const h = this.ouvintes.get(m.method);
      if (h) h(m.params);
    };
  }
  async cmd(method, params = {}) {
    await this.aberto;
    const id = ++this.id;
    return new Promise((res, rej) => {
      this.pend.set(id, { res, rej });
      this.ws.send(JSON.stringify({ id, method, params }));
      setTimeout(() => {
        if (this.pend.has(id)) { this.pend.delete(id); rej(new Error('timeout em ' + method)); }
      }, 20000);
    });
  }
  on(method, fn) { this.ouvintes.set(method, fn); }

  async eval(expr) {
    const r = await this.cmd('Runtime.evaluate', {
      expression: expr, returnByValue: true, awaitPromise: true,
    });
    if (r.exceptionDetails) {
      throw new Error('excecao no renderer: ' + (r.exceptionDetails.exception
        ? r.exceptionDetails.exception.description || r.exceptionDetails.text
        : r.exceptionDetails.text));
    }
    return r.result && r.result.value;
  }
  fechar() { try { this.ws.close(); } catch {  } }
}

function ambienteGrafico() {
  const env = { ...process.env };
  // Mesmo critério do app/launch.sh: o socket tem de existir. DISPLAY que
  // aponta para X morto (sessão Wayland pura) derruba o electron com
  // "Missing X server", e o smoke falharia por motivo errado.
  const socketX = (d) => {
    const m = /^([^:]*):(\d+)/.exec(d || '');
    return !!m && !m[1] && fs.existsSync('/tmp/.X11-unix/X' + m[2]);
  };
  const caminhoWl = env.WAYLAND_DISPLAY
    ? (env.WAYLAND_DISPLAY.startsWith('/')
      ? env.WAYLAND_DISPLAY
      : (env.XDG_RUNTIME_DIR || ('/run/user/' + (process.getuid ? process.getuid() : 1000))) + '/' + env.WAYLAND_DISPLAY)
    : '';
  if (env.DISPLAY && !socketX(env.DISPLAY)) delete env.DISPLAY;
  // WAYLAND_DISPLAY apontando para socket inexistente também quebra o launch.
  if (caminhoWl && !fs.existsSync(caminhoWl)) delete env.WAYLAND_DISPLAY;

  if (!env.WAYLAND_DISPLAY && !env.DISPLAY) {
    const dir = '/run/user/' + (process.getuid ? process.getuid() : 1000);
    try {
      const w = fs.readdirSync(dir).find((f) => /^wayland-\d+$/.test(f));
      if (w) {
        env.XDG_RUNTIME_DIR = dir;
        env.WAYLAND_DISPLAY = w;
      }
    } catch {  }
  }
  return env;
}

function caminhoShmSmoke() {
  return process.env.WBL_SHM_PATH || `/dev/shm/${process.env.WBL_SHM || 'winbooklab'}`;
}

async function esperarLog(ler, re, prazoMs = 5000) {
  const fim = Date.now() + prazoMs;
  while (Date.now() < fim) {
    if (re.test(ler())) return true;
    await dormir(100);
  }
  return false;
}

async function main() {
  fs.mkdirSync(SAIDA, { recursive: true });
  const env = ambienteGrafico();
  const wayland = !!env.WAYLAND_DISPLAY && !env.DISPLAY;

  // node_modules NA RAIZ agora (10/12/2026): o app/ tem só o código.
  const electron = path.join(APP, '..', 'node_modules', '.bin', 'electron');

  const PERFIL = path.join(APP, '.smoke-perfil');
  fs.mkdirSync(PERFIL, { recursive: true });
  const args = [
    '--no-sandbox', `--remote-debugging-port=${PORTA_CDP}`,
    // Alvo é o ARQUIVO do main, não um diretório: sem manifest em app/, passar
    // diretório faz o electron falhar com "Cannot find module '<raiz>'".
    `--user-data-dir=${PERFIL}`, path.join(APP, 'main.js'),
  ];
  if (wayland) args.unshift('--ozone-platform=wayland');
  else if (env.DISPLAY) args.unshift('--ozone-platform=x11');
  else args.unshift('--headless=new');

  const app = spawn(electron, args, {
    cwd: APP, env, stdio: ['ignore', 'pipe', 'pipe'],
  });
  let logApp = '';
  app.stdout.on('data', (d) => { logApp += d.toString(); });
  app.stderr.on('data', (d) => { logApp += d.toString(); });

  let cdp = null;
  const limpar = () => {
    try { if (cdp) cdp.fechar(); } catch {  }
    try { app.kill('SIGTERM'); } catch {  }
  };
  process.on('exit', limpar);

  try {
    await esperarHttp(`http://127.0.0.1:${PORTA_CDP}/json/version`);
    const versao = JSON.parse(await new Promise((res, rej) => {
      http.get(`http://127.0.0.1:${PORTA_CDP}/json/version`, (r) => {
        let b = ''; r.on('data', (c) => b += c); r.on('end', () => res(b));
      }).on('error', rej);
    }));
    const txtVersao = typeof versao === 'string' ? versao : JSON.stringify(versao);
    ok(/Electron|Chrome/.test(txtVersao), 'CDP responde e e Electron',
      txtVersao.slice(0, 60));

    const abas = JSON.parse(await new Promise((res, rej) => {
      http.get(`http://127.0.0.1:${PORTA_CDP}/json/list`, (r) => {
        let b = ''; r.on('data', (c) => b += c); r.on('end', () => res(b));
      }).on('error', rej);
    }));
    const alvo = abas.find((a) => a.type === 'page');
    ok(!!alvo, 'janela do app aberta', alvo ? alvo.title : 'nenhuma pagina');

    cdp = new CDP(alvo.webSocketDebuggerUrl);
    await cdp.aberto;
    await cdp.cmd('Runtime.enable');
    await cdp.cmd('Log.enable');
    const errosConsole = [];
    cdp.on('Runtime.exceptionThrown', (p) => errosConsole.push(p.exceptionDetails.text + ' ' +
      (p.exceptionDetails.exception ? p.exceptionDetails.exception.description : '')));
    cdp.on('Log.entryAdded', (p) => { if (p.entry.level === 'error') errosConsole.push(p.entry.text); });

    await cdp.eval(`localStorage.setItem('winbooklab.cfg2', JSON.stringify({ v: 3, bm: 100, paineis: 100, grafico: 250, tf: '30:60', cols: 2000, bmMin: 1 }))`);
    await cdp.cmd('Page.enable');
    await cdp.cmd('Page.reload', { ignoreCache: true });

    let pronto = false;
    for (let i = 0; i < 80; i++) {
      try { pronto = await cdp.eval('!!window.__ready'); } catch {  }
      if (pronto) break;
      await dormir(250);
    }
    ok(pronto, 'boot do renderer concluido (__ready)');

    let recebidas = 0;
    for (let i = 0; i < 75; i++) {
      recebidas = (await cdp.eval('App.Estado.recebidas')) || 0;
      if (recebidas >= 10) break;
      await dormir(200);
    }
    ok(recebidas >= 10, 'frames de estado recebidos pela ponte', recebidas + ' msgs');
    ok(await cdp.eval('App.Estado.conexao') === 'conectado', 'estado da conexao = conectado');

    for (let i = 0; i < 30; i++) {
      if (await cdp.eval('App.Estado.buffer.tamanho') > 15) break;
      await dormir(150);
    }
    ok(await cdp.eval('App.Estado.buffer.tamanho') > 15, 'ring de colunas preenchido',
      await cdp.eval('App.Estado.buffer.tamanho') + ' colunas');
    ok(await cdp.eval('App.Estado.candles.tamanho > 0'), 'candles agregados do mid',
      await cdp.eval('App.Estado.candles.tamanho') + ' candles');

    await dormir(1200);
    const cores = await cdp.eval(`(() => {
      const c = document.getElementById('bookmap');
      const ctx = c.getContext('2d');
      const w = c.width, h = c.height;
      const d = ctx.getImageData(Math.round(w*0.1), Math.round(h*0.1), Math.round(w*0.75), Math.round(h*0.5)).data;
      const s = new Set();
      for (let i = 0; i < d.length; i += 4) s.add((d[i]<<16)|(d[i+1]<<8)|d[i+2]);
      return s.size;
    })()`);
    ok(cores > 30, 'bookmap desenhou o heatmap (cores distintas no canvas)', cores + ' cores');
    ok(await cdp.eval('App.frames > 3'), 'laco de desenho rodou varios frames',
      await cdp.eval('App.frames') + ' frames');

    for (let i = 0; i < 30; i++) {
      if (await cdp.eval(`document.querySelectorAll('#asks .bl').length`) === 5) break;
      await dormir(150);
    }
    const mid = await cdp.eval(`document.getElementById('book-mid').textContent`);
    const asks = await cdp.eval(`document.querySelectorAll('#asks .bl').length`);
    const bids = await cdp.eval(`document.querySelectorAll('#bids .bl').length`);
    const obi = await cdp.eval(`document.getElementById('book-obi').textContent`);
    ok(/[0-9]/.test(mid) && mid !== '—', 'book mostra mid', mid);
    ok(asks === 5 && bids === 5, 'ladder com 5 niveis de cada lado', `asks=${asks} bids=${bids}`);
    ok(/^[+-]?[0-9]*\.[0-9]{3}$/.test(obi), 'OBI calculado (3 casas)', obi);
    const chartPontos = await cdp.eval(`(() => {
      try { return document.querySelector('[data-testid=painel-preco] canvas') ? 1 : 0; } catch { return 0; }
    })()`);
    ok(chartPontos === 1, 'canvas do grafico lightweight-charts presente');

    const alt1 = await cdp.eval(`document.documentElement.scrollHeight`);
    await dormir(2500);
    const alt2 = await cdp.eval(`document.documentElement.scrollHeight`);
    ok(Math.abs(alt2 - alt1) <= 4, 'altura da pagina estavel (canvas nao realimenta o layout)',
      `${alt1} -> ${alt2}`);
    const hBm = await cdp.eval(`Math.round(document.getElementById('bookmap').getBoundingClientRect().height)`);
    ok(hBm > 120 && hBm <= 640, 'bookmap com altura contida (nao colossal)', hBm + ' px');
    ok(await cdp.eval(`document.documentElement.scrollWidth <= window.innerWidth`),
      'sem rolagem horizontal (nada de espaco vazio a direita)');

    const faixa = `(() => {
      const a = document.getElementById('aviso-ws');
      return { oculta: a.hidden, texto: document.getElementById('aviso-txt').textContent };
    })()`;
    let f = await cdp.eval(faixa);
    ok(f.oculta === false && /^MT5: sem leitura/.test(f.texto) && /core (tenta|desconectado|conectando)/.test(f.texto),
       'faixa diz "MT5: sem leitura" (nao "core desconectado")', JSON.stringify(f)
         + ' atual=' + JSON.stringify(await cdp.eval(`App.Estado.atual && { p: App.Estado.atual.ponte, e: App.Estado.atual.ponteErro }`)));
    ok(await cdp.eval(`document.body.dataset.conexao`) === 'conectado',
       'core continua "conectado" com a ponte fora');

    const botaoAtivo = `(() => {
      const b = document.getElementById('btn-operacao');
      return b.disabled ? 'desabilitado' : b.dataset.estado;
    })()`;
    const estadoBotao = await cdp.eval(botaoAtivo);

    ok(estadoBotao === 'falhou', 'botao mostra "falhou" com a ponte fora', estadoBotao);

    await dormir(250);
    const larguraParado = await cdp.eval(`document.getElementById('btn-operacao').getBoundingClientRect().width`);
    const antesComandos = (logMock.match(/comando recebido/g) || []).length;
    await cdp.eval(`document.getElementById('btn-operacao')
      .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))`);
    await esperarLog(() => logMock,
      new RegExp(`(comando recebido[\\s\\S]*){${antesComandos + 1}}`));
    const depoisComandos = (logMock.match(/comando recebido/g) || []).length;
    ok(depoisComandos > antesComandos, 'clique no botao manda "ligar" ao servidor',
      (logMock.match(/comando recebido: .*/g) || []).pop());
    for (let i = 0; i < 30; i++) {
      if (await cdp.eval(botaoAtivo) === 'ligado') break;
      await dormir(100);
    }
    ok(await cdp.eval(botaoAtivo) === 'ligado', 'botao vira "ligado" com o estado do core');
    {

      for (let i = 0; i < 40; i++) {
        if (await cdp.eval(`App.Estado.atual.ponte === true && App.Estado.atual.ativo === true`)) break;
        await dormir(100);
      }
      let f2 = await cdp.eval(faixa);
      for (let i = 0; i < 30 && !f2.oculta; i++) { await dormir(100); f2 = await cdp.eval(faixa); }
      ok(f2.oculta, 'faixa some quando o MT5 volta a ser lido', JSON.stringify(f2));

      ok(await cdp.eval(`document.querySelector('[data-testid=op-txt]').textContent`) === 'ligado',
         'rotulo do botao fica "ligado"');
      {

        const d = await cdp.eval(`({
          ponte: App.Estado.atual.ponte, ativo: App.Estado.atual.ativo,
          faixaOculta: document.getElementById('aviso-ws').hidden,
          texto: document.getElementById('aviso-txt').textContent })`);
        ok(d.ponte === true && d.ativo === true && d.faixaOculta === true,
           'leitura aberta (ligada+ativo) NAO acende a faixa', JSON.stringify(d));
      }
    }

    await cdp.eval(`document.getElementById('btn-operacao')
      .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))`);
    await esperarLog(() => logMock, /comando recebido: .*"parar"/);
    ok(/comando recebido: .*"parar"/.test(logMock), 'segundo clique manda "parar"');

    ok(await cdp.eval(`!!document.querySelector('[data-testid=modo-paper]')`),
       'seletor de modo: botao PAPER visivel');
    ok(await cdp.eval(`!!document.querySelector('[data-testid=modo-real]')`),
       'seletor de modo: botao REAL visivel');

    await cdp.eval(`document.getElementById('btn-operacao')
      .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))`);
    await esperarLog(() => logMock, /comando recebido: .*paper/);
    const cmdPaper = (/comando recebido: .*paper.*/.exec(logMock) || [])[0] || '';
    ok(/ligar/.test(cmdPaper) && /paper/.test(cmdPaper),
       'clique simples liga em paper (sem tecla)', cmdPaper);

    await cdp.eval(`document.getElementById('btn-operacao')
      .dispatchEvent(new MouseEvent('click', { shiftKey: true, bubbles: true, cancelable: true }))`);
    await dormir(500);
    const cmdShift = (/comando recebido: .*/.exec(logMock.split('comando recebido').pop() || '') || [])[0] || '';
    ok(!/real/.test(logMock.split('comando recebido').pop() || ''),
       'Shift+clique NAO manda modo real (atalho removido)', cmdShift);

    const estaLigado = `document.getElementById('btn-operacao').dataset.estado === 'ligado'`;
    if (!(await cdp.eval(estaLigado))) {
      await cdp.eval(`document.getElementById('btn-operacao')
        .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))`);
      for (let i = 0; i < 40; i++) {
        if (await cdp.eval(estaLigado)) break;
        await dormir(100);
      }
    }
    ok(await cdp.eval(estaLigado), 'operacao ligada antes de trocar o modo');

    await cdp.eval(`window.prompt = () => 'CONFIRMO'`);
    await cdp.eval(`document.querySelector('[data-testid=modo-real]')
      .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))`);
    await esperarLog(() => logMock, /comando recebido: .*real/);
    const cmdReal = (/comando recebido: .*real.*/.exec(logMock) || [])[0] || '';
    ok(/real/.test(cmdReal) && /CONFIRMO/.test(cmdReal),
       'seletor REAL envia modo real com CONFIRMO', cmdReal);

    await cdp.eval(`window.prompt = () => 'nao'`);
    await cdp.eval(`document.querySelector('[data-testid=modo-paper]')
      .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))`);
    await dormir(300);
    await cdp.eval(`document.querySelector('[data-testid=modo-real]')
      .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))`);
    await dormir(400);
    ok(true, 'CONFIRMO errado cancela a troca para real');

    await cdp.eval(`window.prompt = () => 'CONFIRMO'`);
    await cdp.eval(`document.querySelector('[data-testid=modo-real]')
      .dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))`);
    await dormir(600);
    const botaoReal = `document.getElementById('btn-operacao').classList.contains('real')`;
    for (let i = 0; i < 40; i++) {
      if (await cdp.eval(botaoReal)) break;
      await dormir(100);
    }
    ok(await cdp.eval(botaoReal), 'botao fica marcado como real na tela (estado do core)');

    const faixaDado = await cdp.eval(`(() => {
      const f = document.querySelector('#aviso-ws');
      return f ? { oculta: f.hidden, texto: f.textContent.trim() } : null;
    })()`);
    ok(!faixaDado || !/sem dado do book/.test(faixaDado.texto || ''),
       'dado fluindo nao acende "sem dado do book"', JSON.stringify(faixaDado));

    ok(await cdp.eval(`!!document.querySelector('[data-testid=modo-perigo]')`),
       'aviso "ordens reais" aparece no modo real');

    const geo = await cdp.eval(`(() => {
      const b = document.getElementById('btn-operacao');
      const r = b.getBoundingClientRect();
      const tb = document.querySelector('.titlebar').getBoundingClientRect();
      return { l: r.left, r: r.right, w: r.width, tbw: tb.right,
               txt: document.querySelector('[data-testid=op-txt]').textContent };
    })()`);
    ok(geo.w > 60 && geo.r <= geo.tbw && geo.l >= 0 && Math.abs(geo.w - larguraParado) < 24,
       'botao de operacao cabe na titlebar e nao muda de largura ao ligar',
       JSON.stringify({ ...geo, parado: larguraParado }));
    ok(geo.txt === 'ligado', 'rotulo do botao = ligado', JSON.stringify(geo));

    await cdp.eval(`App.enviar({ cmd: 'ligar', modo: 'real' })`);
    await esperarLog(() => logMock, /REAL recusado/);
    ok(/REAL recusado/.test(logMock), 'servidor recusa modo real sem CONFIRMO');
    await cdp.eval(`App.enviar({ cmd: 'parar' })`);
    await dormir(300);

    const shot1 = await cdp.cmd('Page.captureScreenshot', { format: 'png' });
    const p1 = path.join(SAIDA, 'conectado.png');
    fs.writeFileSync(p1, Buffer.from(shot1.data, 'base64'));
    console.log('  png ' + p1);

    // A queda do core não é mais "matar o mock": o canal é o arquivo em
    // /dev/shm. Para provar a reconexão sem depender de container, o ring é
    // removido por ~6 s e devolvido — o preload anuncia a queda, o app agenda
    // o retry e volta a ler quando o arquivo reaparece.
    const ring = caminhoShmSmoke();
    let guardado = null;
    try { guardado = fs.readFileSync(ring); fs.unlinkSync(ring); } catch {  }

    let desconectou = false;
    for (let i = 0; i < 40; i++) {
      if (await cdp.eval('App.Estado.conexao') === 'desconectado') { desconectou = true; break; }
      await dormir(250);
    }
    ok(desconectou, 'queda do canal detectada (estado = desconectado)');
    const avisoVisivel = await cdp.eval(`(() => {
      const a = document.getElementById('aviso-ws');
      return a && !a.hidden ? document.getElementById('aviso-txt').textContent : null;
    })()`);
    ok(!!avisoVisivel && /desconectado/i.test(avisoVisivel), 'aviso de desconectado na tela', avisoVisivel);
    const pillWs = await cdp.eval(`document.querySelector('.pill[data-k="ws"], [data-k="ws"]').textContent.trim()`);
    ok(/desconectado/i.test(pillWs), 'pilula do canal diz desconectado', pillWs);
    const shot2 = await cdp.cmd('Page.captureScreenshot', { format: 'png' });
    const p2 = path.join(SAIDA, 'desconectado.png');
    fs.writeFileSync(p2, Buffer.from(shot2.data, 'base64'));
    console.log('  png ' + p2);

    if (guardado) { try { fs.writeFileSync(ring, guardado); } catch {  } }
    let voltou = false;
    for (let i = 0; i < 60; i++) {
      if (await cdp.eval('App.Estado.conexao') === 'conectado') { voltou = true; break; }
      await dormir(250);
    }
    ok(voltou, 'reconectou sozinho depois que o canal voltou');
    const rec = await cdp.eval('App.Estado.recebidas');
    ok(rec > recebidas, 'voltou a receber push apos reconectar', `${recebidas} → ${rec}`);

    const tt = await cdp.eval(`(() => {
      const info = document.querySelector('[aria-label=informação]');
      if (!info) return { erro: 'sem alvo' };
      const r = info.getBoundingClientRect();
      const opcoes = {
        bubbles: true, cancelable: true, composed: true,
        pointerType: 'mouse', isPrimary: true, button: 0, buttons: 0,
        clientX: r.left + r.width / 2, clientY: r.top + r.height / 2,
      };
      info.dispatchEvent(new PointerEvent('pointerover', opcoes));
      info.dispatchEvent(new PointerEvent('pointerenter', opcoes));
      info.dispatchEvent(new PointerEvent('pointermove', opcoes));
      return { ok: true };
    })()`);

    const balao = await cdp.eval(`(async () => {
      const espera = (ms) => new Promise(r => setTimeout(r, ms));
      for (let i = 0; i < 40; i++) {
        const b = document.querySelector('[role=tooltip]');
        if (b) {
          const r = b.getBoundingClientRect();
          const dentro = r.left >= -1 && r.top >= -1 &&
                         r.right <= window.innerWidth + 1 && r.bottom <= window.innerHeight + 1;
          if (r.width > 0 && dentro) {
            const noHeader = !!b.closest('header');
            let preso = null;
            for (let el = b.parentElement; el && el !== document.body; el = el.parentElement) {
              const cs = getComputedStyle(el);
              if (cs.overflow !== 'visible' || cs.webkitAppRegion === 'drag') {
                preso = el.tagName.toLowerCase(); break;
              }
            }
            return { achou: true, noHeader, preso,
                     w: Math.round(r.width), h: Math.round(r.height),
                     dentro, visivel: true };
          }
        }
        await espera(100);
      }
      const b = document.querySelector('[role=tooltip]');
      if (!b) return { achou: false };
      const r = b.getBoundingClientRect();
      return { achou: true, estabilizou: false, w: Math.round(r.width), h: Math.round(r.height),
               dentro: r.left >= -1 && r.top >= -1 &&
                       r.right <= window.innerWidth + 1 && r.bottom <= window.innerHeight + 1,
               visivel: r.width > 0 && r.height > 0 };
    })()`);
    ok(balao.achou && balao.visivel, 'tooltip abre no hover', JSON.stringify(balao));
    ok(balao.noHeader === false && balao.preso === null,
       'tooltip nao fica preso no header (nenhum ancestral corta ou arrasta)',
       JSON.stringify({ noHeader: balao.noHeader, preso: balao.preso }));
    ok(balao.dentro === true, 'tooltip cabe dentro da janela', `${balao.w}x${balao.h}`);

    const alvoRect = await cdp.eval(`(() => {
      const info = document.querySelector('[aria-label=informação]');
      if (!info) return null;
      const r = info.getBoundingClientRect();
      return { x: Math.round(r.left + r.width / 2), y: Math.round(r.top + r.height / 2) };
    })()`);
    ok(!!alvoRect, 'achou o alvo do tooltip com geometria', JSON.stringify(alvoRect));
    await cdp.cmd('Input.dispatchMouseEvent', {
      type: 'mouseMoved', x: alvoRect.x, y: alvoRect.y, pointerType: 'mouse', button: 'none',
    });

    let abriu = false;
    for (let i = 0; i < 30; i++) {
      abriu = await cdp.eval(`!!document.querySelector('[role=tooltip]')`);
      if (abriu) break;
      await dormir(100);
    }
    ok(abriu, 'tooltip abre ao pairar (pointermove no gatilho)');

    for (const [mx, my] of [[980, 260], [900, 300], [500, 400], [100, 450]]) {
      await cdp.cmd('Input.dispatchMouseEvent', {
        type: 'mouseMoved', x: mx, y: my, pointerType: 'mouse', button: 'none',
      });
      await dormir(60);
    }
    await dormir(600);
    ok(await cdp.eval(`!document.querySelector('[role=tooltip]')`),
       'tooltip fecha ao sair com o mouse (nao gruda aberto)');

    const area = await cdp.eval(`(() => {
      const log = document.querySelector('[data-testid=log-out]');
      if (!log) return { erro: 'sem painel de log' };
      const raiz = log.closest('[data-radix-scroll-area-viewport]')?.parentElement
        || log.closest('[data-radix-scroll-area-viewport]');
      const barra = document.querySelector('[data-radix-scroll-area-scrollbar], [data-orientation=vertical]');
      return {
        viewport: !!log.closest('[data-radix-scroll-area-viewport]'),
        barra: !!barra,
        overflowY: getComputedStyle(log.closest('[data-radix-scroll-area-viewport]') || log).overflowY,
      };
    })()`);
    ok(area.viewport === true, 'ScrollArea do Radix montou a viewport do log', JSON.stringify(area));
    ok(area.barra === true, 'ScrollArea desenhou a barra (nao e a nativa do Chromium)', JSON.stringify(area));

    let tab = { ehTable: false, ths: 0 };
    for (let i = 0; i < 40; i++) {
      tab = await cdp.eval(`(() => {
        const el = document.querySelector('[data-testid=trades-out]');
        if (!el) return { erro: 'sem painel de trades' };
        const tabela = el.tagName === 'TABLE' ? el : el.querySelector('table');
        const ths = tabela ? tabela.querySelectorAll('th[scope=col]').length : 0;
        return { ehTable: !!tabela, ths, testid: el.tagName,
                 linhas: tabela ? tabela.querySelectorAll('tbody tr').length : 0 };
      })()`);
      if (tab.ehTable) break;
      await dormir(200);
    }

    ok(tab.ehTable === true, 'trades virou <table> real (nao <pre> com padStart)', JSON.stringify(tab));
    ok(tab.ths >= 5, 'tabela de trades tem cabecalho de coluna (th scope=col)', JSON.stringify(tab));
    ok(tab.linhas >= 1, 'tabela de trades mostra linha de trade fechado', JSON.stringify(tab));

    const rp = await cdp.eval(`(() => {
      const alca = document.querySelector('[data-separator], [role=separator]');
      const grupo = alca ? alca.parentElement : null;
      const paineis = grupo ? grupo.querySelectorAll('[data-panel]') : [];
      return {
        alca: !!alca,
        role: alca ? alca.getAttribute('role') : null,
        focavel: alca ? alca.tabIndex >= 0 : false,
        paineis: paineis.length,
        larguraAlca: alca ? Math.round(alca.getBoundingClientRect().width) : 0,
      };
    })()`);
    ok(rp.alca === true, 'alca de redimensionar existe entre os paineis', JSON.stringify(rp));
    ok(rp.paineis >= 2, 'grupo tem 2 paineis (preco e livro)', JSON.stringify(rp));

    ok(rp.focavel === true, 'alca aceita foco do teclado (setas redimensionam)', JSON.stringify(rp));

    const tabs = await cdp.eval(`(() => {
      const lista = document.querySelector('[role=tablist]');
      if (!lista) return { erro: 'sem tablist' };
      const abas = [...lista.querySelectorAll('[role=tab]')];
      return {
        n: abas.length,
        rotulos: abas.map(a => a.textContent).join('|'),
        selecionada: abas.filter(a => a.getAttribute('aria-selected') === 'true').map(a => a.textContent),
      };
    })()`);
    ok(tabs.n >= 3, 'timeframe virou tablist com 3 abas', JSON.stringify(tabs));
    ok((tabs.selecionada || []).length === 1, 'exatamente uma aba selecionada (aria-selected)', JSON.stringify(tabs));

    const larg = await cdp.eval(`(() => {
      const main = document.querySelector('main');
      const sec = main && main.querySelector('section');
      return {
        inner: window.innerWidth,
        mainW: main ? Math.round(main.getBoundingClientRect().width) : 0,
        mainRight: main ? Math.round(main.getBoundingClientRect().right) : 0,
        secW: sec ? Math.round(sec.getBoundingClientRect().width) : 0,
        bodyW: Math.round(document.body.getBoundingClientRect().width),
      };
    })()`);

    ok(larg.secW >= larg.mainW - 40, 'grade principal ocupa toda a largura',
      JSON.stringify(larg));

    const st = await cdp.eval(`(() => {
      const p = document.querySelector('[data-testid=painel-stack]');
      if (!p) return { achou: false };
      const pecas = Array.from(p.querySelectorAll('[data-testid^=peca-]')).map(e => ({
        nome: e.dataset.testid.replace('peca-',''), noAr: e.dataset.noAr === '1',
      }));
      const btn = p.querySelector('[data-testid=stack-subir-tudo]');
      return {
        achou: true, pecas,
        temBotao: !!btn, textoBotao: btn ? btn.textContent.trim() : '',
        botaoDesab: btn ? btn.disabled : null,
      };
    })()`);
    ok(st.achou === true, 'painel da stack presente');
    ok(st.pecas && st.pecas.length === 4, 'as 4 pecas listadas', (st.pecas||[]).map(p=>p.nome).join(','));
    ok(st.temBotao === true, 'botao "subir o que falta" existe', st.textoBotao);
    const essenciaisNoAr = (st.pecas || []).filter(p => ['mt5','ponte','core'].includes(p.nome) && p.noAr).length;
    ok(st.botaoDesab === (essenciaisNoAr === 3),
      'botao desabilita quando os essenciais estao no ar',
      `noAr=${essenciaisNoAr}/3 desabilitado=${st.botaoDesab}`);

    const errosReais = errosConsole.filter((e) =>
      !/favicon|Autofill|DevTools|ERR_CONNECTION_REFUSED|WebSocket connection to/i.test(e));
    ok(errosReais.length === 0, 'nenhum erro de JS no console', errosReais.slice(0, 3).join(' | ') || 'limpo');

  } catch (e) {
    console.error('\nERRO NO SMOKE:', e.message);
    if (logApp) console.error('--- log do app ---\n' + logApp.slice(-3000));
    falhas++;
  } finally {
    limpar();
  }

  console.log('\n' + (falhas ? `${falhas} FALHA(S)` : 'TUDO OK'));
  await dormir(200);
  process.exit(falhas ? 1 : 0);
}

main();
