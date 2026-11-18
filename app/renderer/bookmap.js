// bookmap.js — heatmap de profundidade do book, estilo Bookmap.
//
// O QUE E DESENHADO
//   X = tempo (uma coluna por snapshot recebido pelo WS, sem agregar)
//   Y = preco (alto em cima, baixo embaixo — orientacao normal de grafico)
//   cor = volume PARADO naquele preco naquele instante
//
// O QUE MUDOU EM RELACAO AO APP ANTIGO
//   Antes cada frame vinha de uma query (getBookmap) que devolvia o mapa inteiro
//   achatado em `celulas` [col, lado, preco, vol, ...] e o canvas redesenha tudo
//   do zero a cada 2 s. Aqui o dado e um ring em memoria (Estado.buffer) e o
//   desenho le so as colunas visiveis — o custo e proporcional ao que aparece na
//   tela, nao ao tamanho do historico. A paleta, o painel de volume agressivo, o
//   tooltip, o zoom e o pan sao os mesmos.
//
// POR QUE RETANGULOS DIRETOS E NAO ImageData
//   ImageData e preenchido de cima para baixo (inverte o Y se voce esquecer) e a
//   escala de gamma achatava tudo num bloco. Retangulo por (coluna, preco) em
//   coordenada de tela nao tem orientacao para errar.
//
// ESCALA DE COR
//   Percentil 98 das celulas VISIVEIS (nao o maximo) + raiz quarta. A profundidade
//   tem cauda longa (uma parede sozinha domina), entao escala linear ou gamma
//   simples viram bloco laranja uniforme.
'use strict';

(function (raiz) {
  // Duas paletas: BID (compra, abaixo do mid) e ASK (venda, acima).
  // Pintar os dois com a mesma cor esconde a informacao mais util do bookmap:
  // onde esta a parede de compra e onde esta a de venda.
  const PAL_BID = [
    [13, 17, 23], [8, 44, 76], [12, 70, 118], [16, 100, 150],
    [22, 130, 160], [45, 160, 140], [90, 190, 110], [170, 210, 90], [230, 230, 120],
  ];
  const PAL_ASK = [
    [13, 17, 23], [70, 20, 24], [110, 28, 30], [150, 42, 38],
    [190, 66, 44], [220, 100, 48], [240, 140, 52], [250, 185, 70], [255, 225, 130],
  ];
  const N_PAL = 8;
  const LADO_BID = 2;
  const LADO_ASK = 1;

  function corDe(valor, vmax, lado) {
    const P = (lado === LADO_BID) ? PAL_BID : PAL_ASK;
    if (!(valor > 0)) return P[0];
    let x = Math.sqrt(Math.sqrt(valor / vmax));   // raiz quarta: cauda longa
    if (x > 1) x = 1;
    const f = x * N_PAL;
    const i = Math.min(N_PAL - 1, Math.floor(f));
    const t = f - i;
    const a = P[i], b = P[i + 1];
    return [
      (a[0] + (b[0] - a[0]) * t) | 0,
      (a[1] + (b[1] - a[1]) * t) | 0,
      (a[2] + (b[2] - a[2]) * t) | 0,
    ];
  }

  const Bookmap = {
    canvas: null,
    ctx: null,
    statusEl: null,
    minJanela: 15,            // minutos visiveis por padrao
    zoomCols: null,           // null = enquadra a janela inteira
    panCol: 0,                // colunas a partir do fim
    hover: null,
    arrastando: false,
    arrastouX: null,
    frames: 0,
    ultimoMs: 0,
  };

  const mL = 8, mR = 68, mT = 8, mB = 24;
  const FRAC_VOL = 0.18;      // fracao da altura do painel de volume agressivo

  let ctx = null;

  // teto de cor: percentil 98 das celulas das colunas visiveis
  function tetoDeCor(colunas) {
    const vals = [];
    let passo = 1;
    for (const c of colunas) for (const cel of c.celulas) vals.push(cel[2]);
    if (!vals.length) return 1;
    if (vals.length > 12000) passo = Math.floor(vals.length / 12000);
    const amostra = [];
    for (let i = 0; i < vals.length; i += passo) amostra.push(vals[i]);
    amostra.sort((a, b) => a - b);
    const q = amostra[Math.floor(amostra.length * 0.98)];
    return q > 0 ? q : 1;
  }

  // ---------- geometria ----------
  function geometria(w, h) {
    const gwT = Math.max(1, w - mL - mR);
    const ghT = Math.max(1, h - mT - mB);
    const ghVol = Math.round(ghT * FRAC_VOL);
    const gh = Math.max(1, ghT - ghVol - 6);
    return { gwT, ghT, ghVol, gh, yVol: mT + gh + 6 };
  }

  // Janela visivel: indices [i0, i1) dentro do buffer.
  // `nJanela` = quantas colunas a janela de tempo escolhida comporta.
  function janela(estado, nJanela) {
    const total = estado.buffer.tamanho;
    if (!total) return { i0: 0, i1: 0, base: 0, n: 0, total: 0 };
    const base = Math.max(0, total - nJanela);          // inicio da janela de tempo
    const disponiveis = total - base;
    const visiveis = Math.min(disponiveis, Bookmap.zoomCols || disponiveis);
    const i1 = Math.max(base + visiveis, base + 1);
    const i0 = Math.max(base, i1 - visiveis - Bookmap.panCol);
    return { i0, i1: Math.min(total, i0 + visiveis), base, n: visiveis, total };
  }

  // converte coordenada de tela em coluna/preco
  function hitTest(mx, my, estado, jan, precoMin, precoMax, tick) {
    if (!jan.total) return null;
    const w = Bookmap.canvas.clientWidth, h = Bookmap.canvas.clientHeight;
    const { gwT, ghT, gh } = geometria(w, h);
    if (mx < mL || mx > mL + gwT) return null;
    if (my < mT || my > mT + ghT) return null;

    const n = Math.max(1, jan.i1 - jan.i0);
    const cw = gwT / n;
    const idx = Math.min(jan.i1 - 1, jan.i0 + Math.floor((mx - mL) / cw));

    const nLin = Math.round((precoMax - precoMin) / tick) + 1;
    const ppu = gh / nLin;
    const linha = Math.max(0, Math.min(nLin - 1, Math.floor((my - mT) / ppu)));
    const preco = precoMax - linha * tick;

    const c = estado.buffer.em(idx);
    if (!c) return null;
    let volume = null, precoAprox = null, ladoVol = null;
    // A mesma coluna pode ter bid e ask no mesmo preco (mercado travado); somar
    // mistura parede de compra com parede de venda, entao mostra os dois.
    let b = 0, a = 0, achou = false;
    for (const [l, p, v] of c.celulas) {
      if (p === preco) { achou = true; if (l === LADO_BID) b += v; else a += v; }
    }
    if (achou) {
      volume = b + a;
      ladoVol = b > 0 && a > 0 ? 'bid+ask' : (b >= a ? 'bid' : 'ask');
    } else {
      let melhor = Infinity;
      for (const [l, p, v] of c.celulas) {
        const d = Math.abs(p - preco);
        if (d < melhor) { melhor = d; volume = v; precoAprox = p; ladoVol = l === LADO_BID ? 'bid' : 'ask'; }
      }
      if (precoAprox !== null && melhor > tick * 2) { volume = null; precoAprox = null; ladoVol = null; }
    }

    return {
      idx, preco, precoAprox, volume, ladoVol,
      compra: c.compra, venda: c.venda, t: c.ts,
      noVolume: my > mT + gh,
      x: mx, y: my,
    };
  }

  function desenhaTooltip() {
    const hv = Bookmap.hover;
    if (!hv || !hv.t) return;
    const f = new Date(hv.t * 1000).toLocaleTimeString('pt-BR', {
      hour: '2-digit', minute: '2-digit', second: '2-digit',
      timeZone: 'America/Sao_Paulo',
    });
    const linhas = [
      f,
      hv.noVolume
        ? `compra ${Math.round(hv.compra ?? 0)} · venda ${Math.round(hv.venda ?? 0)}`
        : (hv.volume === null
            ? `preço ${hv.preco} · sem nível`
            : `preço ${hv.precoAprox ?? hv.preco} · ${hv.ladoVol || ''} ${Math.round(hv.volume)}` +
              (hv.precoAprox ? ' (próximo)' : '')),
    ];
    ctx.font = '11px ui-monospace, monospace';
    const larg = Math.max(...linhas.map(l => ctx.measureText(l).width)) + 14;
    const alt = linhas.length * 14 + 8;
    // posiciona no lado oposto ao cursor para nao cobrir o dado
    let bx = hv.x + 14, by = hv.y + 14;
    if (bx + larg > Bookmap.canvas.clientWidth - 6) bx = hv.x - larg - 14;
    if (bx < 4) bx = 4;
    if (by + alt > Bookmap.canvas.clientHeight - 6) by = hv.y - alt - 14;
    if (by < 4) by = 4;

    ctx.fillStyle = 'rgba(22,28,41,0.96)';
    ctx.strokeStyle = 'rgba(79,140,255,0.7)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    ctx.roundRect(bx, by, larg, alt, 5);
    ctx.fill(); ctx.stroke();

    ctx.fillStyle = '#e6ebf5';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    linhas.forEach((l, i) => ctx.fillText(l, bx + 7, by + 5 + i * 14));
  }

  function desenhaCrosshair() {
    const hv = Bookmap.hover;
    if (!hv) return;
    const w = Bookmap.canvas.clientWidth;
    const { gwT } = geometria(w, Bookmap.canvas.clientHeight);
    ctx.strokeStyle = 'rgba(79,140,255,0.45)';
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(hv.x, mT); ctx.lineTo(hv.x, Bookmap.canvas.clientHeight - mB);
    ctx.moveTo(mL, hv.y); ctx.lineTo(mL + gwT, hv.y);
    ctx.stroke();
    ctx.setLineDash([]);
  }

  // Desenha. `estado` = Estado (ring + config). Chamado pelo laco de app.js.
  function desenhar(estado) {
    const canvas = Bookmap.canvas;
    if (!canvas || !ctx) return;
    const dpr = raiz.devicePixelRatio || 1;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    if (!w || !h) return;
    if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
      canvas.width = Math.round(w * dpr);
      canvas.height = Math.round(h * dpr);
    }
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = '#0d1117';
    ctx.fillRect(0, 0, w, h);

    const buf = estado.buffer;
    if (!buf || !buf.tamanho) {
      ctx.fillStyle = '#8b949e';
      ctx.font = '13px system-ui, sans-serif';
      ctx.textBaseline = 'top';
      ctx.fillText(estado.conexao === 'conectado'
        ? 'aguardando dados do core…'
        : 'desconectado — sem dados do core', 16, 14);
      return;
    }

    // Quantas colunas a janela de tempo escolhida comporta.
    const nJanela = estado.colunasDaJanela(Bookmap.minJanela);
    const jan = janela(estado, nJanela);
    const colunas = [];
    for (let i = jan.i0; i < jan.i1; i++) {
      const c = buf.em(i);
      if (c) colunas.push(c);
    }
    if (!colunas.length) return;

    // Faixa de preco da janela visivel (nao do historico inteiro): com zoom, a
    // escala acompanha o que aparece.
    let pMin = Infinity, pMax = -Infinity;
    for (const c of colunas) for (const [, p] of c.celulas) {
      if (p < pMin) pMin = p;
      if (p > pMax) pMax = p;
    }
    if (!(pMin < pMax)) { pMin -= 10; pMax += 10; }
    const tick = 5;                       // WIN: tick de 5 pontos
    pMin = Math.floor(pMin / tick) * tick;
    pMax = Math.ceil(pMax / tick) * tick;

    const { gwT, ghT, ghVol, gh, yVol } = geometria(w, h);
    const nLin = Math.round((pMax - pMin) / tick) + 1;
    const ppu = gh / nLin;
    const visiveis = colunas.length;
    const cwVis = gwT / visiveis;

    // ---- celulas (so as visiveis) ----
    const vmax = tetoDeCor(colunas);
    const cacheCor = new Map();           // (lado|vol) -> rgb: evita recomputar
    for (let k = 0; k < colunas.length; k++) {
      const c = colunas[k];
      const x = mL + k * cwVis;
      for (const [lado, preco, volume] of c.celulas) {
        const linha = Math.round((pMax - preco) / tick);
        if (linha < 0 || linha >= nLin) continue;
        const chave = lado + '|' + volume;
        let cor = cacheCor.get(chave);
        if (!cor) {
          const r = corDe(volume, vmax, lado);
          cor = `rgb(${r[0]},${r[1]},${r[2]})`;
          cacheCor.set(chave, cor);
        }
        ctx.fillStyle = cor;
        ctx.fillRect(x, mT + linha * ppu, Math.max(1, cwVis), Math.max(1, ppu));
      }
    }

    // ---- linha do mid ----
    ctx.strokeStyle = 'rgba(255,255,255,0.8)';
    ctx.lineWidth = 1;
    ctx.beginPath();
    let iniciou = false;
    for (let k = 0; k < colunas.length; k++) {
      const m = colunas[k].mid;
      if (m === null || !Number.isFinite(m)) { iniciou = false; continue; }
      const x = mL + k * cwVis + cwVis / 2;
      const y = mT + ((pMax - m) / tick) * ppu + ppu / 2;
      if (!iniciou) { ctx.moveTo(x, y); iniciou = true; } else ctx.lineTo(x, y);
    }
    ctx.stroke();

    // ---- painel de VOLUME AGRESSIVO (embaixo, mesmo eixo de colunas) ----
    ctx.fillStyle = 'rgba(13,17,23,0.9)';
    ctx.fillRect(mL, yVol, gwT, ghVol);
    ctx.strokeStyle = 'rgba(48,54,61,0.9)';
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(mL, yVol); ctx.lineTo(mL + gwT, yVol); ctx.stroke();

    let temVolume = false;
    for (const c of colunas) if (c.compra || c.venda) { temVolume = true; break; }
    if (temVolume) {
      let vmaxVol = 1;
      for (const c of colunas) vmaxVol = Math.max(vmaxVol, c.compra, c.venda);
      const meio = yVol + ghVol / 2;
      const meiaAlt = ghVol / 2 - 2;
      for (let k = 0; k < colunas.length; k++) {
        const c = colunas[k];
        const x = mL + k * cwVis;
        const hc = (c.compra / vmaxVol) * meiaAlt;
        const hv = (c.venda / vmaxVol) * meiaAlt;
        if (hc > 0.4) { ctx.fillStyle = 'rgba(63,185,80,0.85)'; ctx.fillRect(x, meio - hc, Math.max(1, cwVis), hc); }
        if (hv > 0.4) { ctx.fillStyle = 'rgba(248,81,73,0.85)'; ctx.fillRect(x, meio, Math.max(1, cwVis), hv); }
      }
      ctx.strokeStyle = 'rgba(139,148,158,0.35)';
      ctx.beginPath(); ctx.moveTo(mL, meio); ctx.lineTo(mL + gwT, meio); ctx.stroke();
    } else {
      ctx.fillStyle = 'rgba(139,148,158,0.55)';
      ctx.font = '10px system-ui, sans-serif';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText('volume agressivo: o core ainda não manda', mL + 8, yVol + ghVol / 2);
    }

    // ---- eixo de preco (direita) ----
    ctx.fillStyle = '#8b949e';
    ctx.font = '10px ui-monospace, monospace';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    for (let k = 0; k <= 5; k++) {
      const y = mT + gh * (k / 5);
      const preco = pMax - (pMax - pMin) * (k / 5);
      ctx.fillText(String(Math.round(preco / tick) * tick), mL + gwT + 6, y);
    }

    // ---- eixo de tempo ----
    ctx.textAlign = 'center';
    ctx.textBaseline = 'top';
    const nT = 6;
    for (let k = 0; k <= nT; k++) {
      const idx = Math.min(colunas.length - 1, Math.round((visiveis - 1) * k / nT));
      const t = colunas[idx].ts;
      if (!t) continue;
      const lbl = new Date(t * 1000).toLocaleTimeString('pt-BR', {
        hour: '2-digit', minute: '2-digit', second: '2-digit',
        timeZone: 'America/Sao_Paulo',
      });
      ctx.textAlign = k === 0 ? 'left' : (k === nT ? 'right' : 'center');
      ctx.fillText(lbl, mL + gwT * (k / nT), yVol + ghVol + 4);
    }

    // ---- legenda de cor: duas rampas, uma por lado ----
    const lgW = 78, lgH = 6;
    let lgY = mT + 4;
    for (const [lado, nome] of [[LADO_BID, 'bid'], [LADO_ASK, 'ask']]) {
      const lgX = mL + 4;
      for (let i = 0; i < lgW; i++) {
        const r = corDe((i / lgW) * vmax, vmax, lado);
        ctx.fillStyle = `rgb(${r[0]},${r[1]},${r[2]})`;
        ctx.fillRect(lgX + i, lgY, 1, lgH);
      }
      ctx.strokeStyle = 'rgba(139,148,158,0.4)';
      ctx.lineWidth = 1;
      ctx.strokeRect(lgX + 0.5, lgY + 0.5, lgW, lgH);
      ctx.fillStyle = '#8b949e';
      ctx.font = '9px system-ui, sans-serif';
      ctx.textAlign = 'left';
      ctx.textBaseline = 'middle';
      ctx.fillText(nome, lgX + lgW + 5, lgY + lgH / 2);
      lgY += lgH + 4;
    }
    ctx.textAlign = 'left';
    ctx.textBaseline = 'top';
    ctx.fillText(`0 → ${Math.round(vmax)}`, mL + 4, lgY + 2);

    // ---- status ----
    if (Bookmap.statusEl) {
      const zoom = Bookmap.zoomCols ? ` · zoom ${visiveis}/${jan.base >= 0 ? Math.min(visiveis + Bookmap.panCol, buf.tamanho - jan.base) : visiveis}` : '';
      Bookmap.statusEl.textContent =
        `${visiveis} de ${buf.tamanho} snapshots · janela ${Bookmap.minJanela} min · ` +
        `${Math.round(pMin)}–${Math.round(pMax)}${zoom}`;
    }

    // ---- crosshair + tooltip (por ultimo, por cima de tudo) ----
    desenhaCrosshair();
    desenhaTooltip();

    Bookmap.frames++;
    Bookmap.ultimoMs = Date.now();
  }

  function init(estado) {
    Bookmap.canvas = document.getElementById('bookmap');
    if (!Bookmap.canvas) return false;
    ctx = Bookmap.canvas.getContext('2d');
    Bookmap.ctx = ctx;
    Bookmap.statusEl = document.getElementById('bm-status');

    const ctrl = document.getElementById('bm-ctrl');
    if (ctrl) ctrl.addEventListener('click', (e) => {
      const b = e.target.closest('button[data-bm-min]');
      if (!b) return;
      [...ctrl.querySelectorAll('button')].forEach(x => x.classList.remove('on'));
      b.classList.add('on');
      Bookmap.minJanela = Math.max(1, parseInt(b.dataset.bmMin, 10) || 15);
      Bookmap.zoomCols = null; Bookmap.panCol = 0;      // trocar de janela reseta o zoom
      Bookmap.hover = null;
      estado.sujo.bm = true;
    });
    raiz.addEventListener('resize', () => { estado.sujo.bm = true; });

    const pos = (ev) => {
      const r = Bookmap.canvas.getBoundingClientRect();
      return { x: ev.clientX - r.left, y: ev.clientY - r.top };
    };

    // Guarda a ultima geometria para o hit test (muda a cada desenho).
    let geoAtual = { jan: null, pMin: 0, pMax: 0 };

    Bookmap.canvas.addEventListener('mousemove', (ev) => {
      const p = pos(ev);
      if (Bookmap.arrastando && Bookmap.arrastouX !== null) {
        const w = Bookmap.canvas.clientWidth;
        const { gwT } = geometria(w, Bookmap.canvas.clientHeight);
        const nJanela = estado.colunasDaJanela(Bookmap.minJanela);
        const jan = janela(estado, nJanela);
        const cw = gwT / Math.max(1, jan.i1 - jan.i0);
        const dCols = Math.round((Bookmap.arrastouX - p.x) / cw);
        if (dCols !== 0) {
          const maxPan = Math.max(0, (estado.buffer.tamanho - jan.base) - (jan.i1 - jan.i0));
          Bookmap.panCol = Math.max(0, Math.min(maxPan, Bookmap.panCol + dCols));
          Bookmap.arrastouX = p.x;
          estado.sujo.bm = true;
        }
        return;
      }
      if (!geoAtual.jan) return;
      const hit = hitTest(p.x, p.y, estado, geoAtual.jan, geoAtual.pMin, geoAtual.pMax, 5);
      Bookmap.hover = hit;
      Bookmap.canvas.style.cursor = hit ? 'crosshair' : 'default';
      estado.sujo.bm = true;
    });

    Bookmap.canvas.addEventListener('mouseleave', () => {
      Bookmap.hover = null;
      estado.sujo.bm = true;
    });

    Bookmap.canvas.addEventListener('mousedown', (ev) => {
      if (ev.button !== 0) return;
      Bookmap.arrastando = true;
      Bookmap.arrastouX = pos(ev).x;
      Bookmap.canvas.style.cursor = 'grabbing';
    });

    raiz.addEventListener('mouseup', () => {
      if (!Bookmap.arrastando) return;
      Bookmap.arrastando = false;
      Bookmap.arrastouX = null;
      Bookmap.canvas.style.cursor = 'crosshair';
    });

    // zoom por scroll, ancorado no cursor
    Bookmap.canvas.addEventListener('wheel', (ev) => {
      const buf = estado.buffer;
      if (!buf.tamanho) return;
      ev.preventDefault();
      const w = Bookmap.canvas.clientWidth;
      const { gwT } = geometria(w, Bookmap.canvas.clientHeight);
      const nJanela = estado.colunasDaJanela(Bookmap.minJanela);
      const jan = janela(estado, nJanela);
      const atual = jan.i1 - jan.i0;
      const p = pos(ev);
      const frac = Math.max(0, Math.min(1, (p.x - mL) / gwT));
      const base = jan.base;
      const visTotal = Math.min(atual, buf.tamanho - base);
      const colSobCursor = Math.max(0, Math.min(visTotal, visTotal - Bookmap.panCol)) + frac * Math.min(atual, visTotal);

      const fator = ev.deltaY < 0 ? 0.8 : 1.25;
      let novo = Math.round(Math.min(atual, buf.tamanho - base) * fator);
      novo = Math.max(10, Math.min(buf.tamanho - base, novo));
      if (novo === atual) return;
      Bookmap.zoomCols = novo >= (buf.tamanho - base) ? null : novo;

      const vis = Math.min(buf.tamanho - base, Bookmap.zoomCols || (buf.tamanho - base));
      const colIniAlvo = colSobCursor - frac * vis;
      Bookmap.panCol = Math.max(0, Math.min(buf.tamanho - base - vis, Math.round((buf.tamanho - base - vis) - colIniAlvo)));
      estado.sujo.bm = true;
    }, { passive: false });

    // duplo clique: volta ao enquadramento da janela
    Bookmap.canvas.addEventListener('dblclick', () => {
      Bookmap.zoomCols = null; Bookmap.panCol = 0;
      estado.sujo.bm = true;
    });

    // Expoe a geometria do ultimo desenho para o hit-test. Fixado depois do
    // desenho real (ver `desenhar`): sem isso o tooltip erra o alvo com zoom.
    Bookmap._atualizaGeo = () => {
      const nJanela = estado.colunasDaJanela(Bookmap.minJanela);
      const jan = janela(estado, nJanela);
      const cols = [];
      for (let i = jan.i0; i < jan.i1; i++) { const c = estado.buffer.em(i); if (c) cols.push(c); }
      let pMin = Infinity, pMax = -Infinity;
      for (const c of cols) for (const [, pr] of c.celulas) { if (pr < pMin) pMin = pr; if (pr > pMax) pMax = pr; }
      if (!(pMin < pMax)) { pMin = 0; pMax = 1; }
      geoAtual = { jan, pMin: Math.floor(pMin / 5) * 5, pMax: Math.ceil(pMax / 5) * 5 };
    };

    // marca o botao da janela inicial
    if (ctrl) [...ctrl.querySelectorAll('button')].forEach(b =>
      b.classList.toggle('on', +b.dataset.bmMin === Bookmap.minJanela));

    return true;
  }

  Bookmap.init = init;
  Bookmap.desenhar = (estado) => {
    if (Bookmap._atualizaGeo) Bookmap._atualizaGeo();
    desenhar(estado);
  };
  Bookmap.definirJanela = (min) => {
    Bookmap.minJanela = Math.max(1, parseInt(min, 10) || 15);
    Bookmap.zoomCols = null; Bookmap.panCol = 0;
    const ctrl = document.getElementById('bm-ctrl');
    if (ctrl) [...ctrl.querySelectorAll('button')]
      .forEach(b => b.classList.toggle('on', +b.dataset.bmMin === Bookmap.minJanela));
  };

  raiz.Bookmap = Bookmap;
})(typeof globalThis !== 'undefined' ? globalThis : this);
