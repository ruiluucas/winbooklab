// app.js — cliente do core. Sem query, sem orquestracao de infraestrutura.
//
// FLUXO
//   WebSocket (nucleo/reconexao.js) --frame--> Estado.aplicar() --sujo--> rAF
//   --(ritmo configurado)--> pinta bookmap / book / candles / paineis.
//
//   O push chega a 10x/s mas o DOM nunca e tocado dentro do onmessage: mensagem
//   so muda dado, e `sujo` marca o que precisa repintar. Cada painel tem sua
//   cadencia (3 frames/s no bookmap por padrao) — e o que mantem a interface
//   fluida com 10 msg/s chegando.
//
//   OPERACAO E UM SO BOTAO. Ligar a leitura do MT5 e ligar a estrategia eram
//   dois controles (e nem juntos bastavam: ponta ligada sem regra nao decide
//   nada). Agora o core publica `ponte` + `ativo` e o botao desenha isso via
//   nucleo/operacao.js — a tela repete o core, nao decide nada.
'use strict';

(function (raiz) {
  const N = raiz.Nucleo;
  const Estado = raiz.Estado;
  const Bookmap = raiz.Bookmap;
  const { ClienteWS, PoliticaReconexao } = N.reconexao;
  const Operacao = N.operacao;

  const $ = (id) => document.getElementById(id);
  const fmt = (n) => (n === undefined || n === null || !Number.isFinite(n)) ? '—'
    : Math.round(n).toLocaleString('pt-BR');
  const fmtP = (n) => (n === undefined || n === null || !Number.isFinite(n)) ? '—'
    : Number(n).toLocaleString('pt-BR', { minimumFractionDigits: 0 });

  // ==================== config ====================
  const CFG_PADRAO = {
    ws: 'ws://127.0.0.1:8765',
    bm: 300,            // ms entre redraws do bookmap
    paineis: 200,       // ms entre redraws do book/paineis
    grafico: 500,       // ms entre updates do grafico
    tf: '30:60',        // "min:bucket"
    cols: 2000,         // colunas do ring
    bmMin: 15,          // janela do bookmap em minutos
  };
  let cfg = { ...CFG_PADRAO };

  function carregaConfig() {
    try {
      const salvo = JSON.parse(localStorage.getItem('winbooklab.cfg2') || '{}');
      cfg = { ...CFG_PADRAO, ...salvo };
    } catch { cfg = { ...CFG_PADRAO }; }
    if (!/^wss?:\/\/.+/.test(cfg.ws)) cfg.ws = CFG_PADRAO.ws;
  }
  function salvaConfig() {
    try { localStorage.setItem('winbooklab.cfg2', JSON.stringify(cfg)); } catch { /* sem storage */ }
  }

  // ==================== diagnostico ====================
  const LOG_MAX = 120;
  const linhasLog = [];
  function log(txt) {
    const h = new Date().toLocaleTimeString('pt-BR', { hour12: false, timeZone: 'America/Sao_Paulo' });
    linhasLog.push(`${h}  ${txt}`);
    if (linhasLog.length > LOG_MAX) linhasLog.splice(0, linhasLog.length - LOG_MAX);
    const el = $('log-out');
    if (el) el.textContent = linhasLog.join('\n');
  }

  function msg(txt, kind) {
    const el = $('ctl-msg');
    if (!el) return;
    el.textContent = txt;
    el.className = 'ctl-msg' + (kind ? ' ' + kind : '');
    clearTimeout(msg._t);
    msg._t = setTimeout(() => { el.textContent = ''; el.className = 'ctl-msg'; }, 4000);
  }

  // ==================== tooltip flutuante ====================
  const TT = document.createElement('div');
  TT.id = 'tt';
  document.body.appendChild(TT);
  let ttAtual = null;

  function mostraTip(el) {
    const bruto = el.getAttribute('data-tip');
    if (!bruto) return;
    ttAtual = el;
    TT.textContent = '';
    bruto.split('\n').forEach((linha, i) => {
      const d = document.createElement('div');
      d.textContent = linha;
      d.className = i === 0 ? 'tt-titulo' : (i === 1 ? 'tt-sub' : 'tt-linha');
      TT.appendChild(d);
    });
    TT.classList.add('on');
    // medir DEPOIS de exibir: offsetWidth ja respeita o max-width do CSS
    const tw = TT.offsetWidth, th = TT.offsetHeight;
    const r = el.getBoundingClientRect();
    const margem = 8;
    let left = r.left + r.width / 2 - tw / 2;
    left = Math.max(margem, Math.min(left, raiz.innerWidth - tw - margem));
    let top = r.bottom + 8;
    if (top + th > raiz.innerHeight - margem) top = r.top - th - 8;
    if (top < margem) top = margem;
    TT.style.left = Math.round(left) + 'px';
    TT.style.top = Math.round(top) + 'px';
  }
  function escondeTip() { TT.classList.remove('on'); ttAtual = null; }

  document.addEventListener('mouseover', (e) => {
    const el = e.target.closest('[data-tip]');
    if (el && el !== ttAtual) mostraTip(el);
  });
  document.addEventListener('mouseout', (e) => {
    const el = e.target.closest('[data-tip]');
    if (!el) return;
    const para = e.relatedTarget;
    if (!para || !el.contains(para)) escondeTip();
  });
  raiz.addEventListener('scroll', escondeTip, true);
  raiz.addEventListener('blur', escondeTip);

  // ==================== janela ====================
  $('w-min').onclick = () => raiz.win.min();
  $('w-max').onclick = () => raiz.win.max();
  $('w-close').onclick = () => raiz.win.close();
  raiz.win.onState((m) => { $('w-max').title = m ? 'Restaurar' : 'Maximizar'; });

  // ==================== conexao ====================
  let cliente = null;

  function pill(k) { return document.querySelector(`.pill[data-k="${k}"]`); }
  function pilula(k, on, texto, tip) {
    const el = pill(k);
    if (!el) return;
    el.classList.toggle('on', !!on);
    if (texto != null) el.lastChild.textContent = ' ' + texto;
    if (tip) el.setAttribute('data-tip', Array.isArray(tip) ? tip.join('\n') : tip);
  }

  function pintaConexao() {
    const c = Estado.conexao;
    const ligado = c === 'conectado';
    const conectando = c === 'conectando';
    // DUAS COISAS DIFERENTES, antes confundidas numa só:
    //   `conexao` = o app fala com o core (este WebSocket)
    //   `ponte`   = o core fala com o MT5 (estado que o core publica)
    // Com o core no ar e a ponte fora, a faixa dizia "desconectado" e
    // escondia o fato de que o core está vivo e respondendo.
    const coreOk = c === 'conectado';
    // A leitura abre em DOIS tempos: `ponte` (conexões) e `ativo` (regra
    // autorizada, que espera o dia aquecer). "Ligando" não é erro.
    // (string explícita: com `ponte` booleano, `false || 'ligada'` vira `'ligada'`)
    let leitura = 'desconhecida';
    if (Estado.atual) {
      leitura = Estado.atual.ponte ? 'ligada' : (Estado.atual.ativo ? 'ligando' : 'desligada');
    }
    raiz.document.body.dataset.conexao = c;
    $('ws-endereco').textContent = Estado.url;
    $('ws-endereco').title = Estado.url;
    pilula('ws', ligado || conectando,
      conectando ? 'conectando…' : (ligado ? 'conectado' : 'desconectado'), [
      `WebSocket — ${ligado ? 'conectado' : conectando ? 'conectando' : 'desconectado'}`,
      Estado.url,
      ligado ? `${Estado.recebidas} mensagens recebidas · ${Estado.enviadas} comandos enviados`
            : 'O core não está respondendo nesta porta. Reconecta sozinho a cada 2 s.',
      'Core = coletor + estratégia rodando em container; o app só consome o push.',
    ]);

    const desligado = !ligado;
    const aviso = $('aviso-ws');
    if (aviso) {
      // A faixa aparece quando QUALQUER elo cai — mas diz QUAL caiu.
      // `ponte=true` no contrato = LEITURA ABERTA (equivalente a ponte=ligada;
      // o core publica assim quando `ativo` também está em pé). Aceitar os
      // dois evita a faixa de "sem leitura" com tudo funcionando.
      const ponteRuim = coreOk && leitura !== 'ligada';
      aviso.hidden = !(desligado || ponteRuim);
      if (desligado) {
        aviso.classList.toggle('tentando', conectando);
        $('aviso-txt').textContent = conectando
          ? `core: conectando em ${Estado.url}…`
          : `core: desconectado — ${Estado.url} · reconectando a cada 2 s`;
      } else if (ponteRuim) {
        aviso.classList.toggle('tentando', leitura === 'ligando');
        // `Estado.atual` é o frame normalizado: `ponteErro`, não `ponte_erro`.
        const erro = Estado.atual && Estado.atual.ponteErro;
        $('aviso-txt').textContent = leitura === 'ligando'
          ? 'MT5: ligando a leitura…'
          : `MT5: sem leitura${erro ? ' — ' + erro.split(':').slice(0, 2).join(':').slice(0, 70) : ''}`
            + ' · o core tenta de novo a cada 2 s';
      }
    }

    // Comando sem conexao nao vai a lugar nenhum: desabilita o botao de
    // operacao (e diz por que, em vez de o clique nao fazer nada).
    $('btn-operacao').disabled = !ligado;
    if (!ligado) {
      Estado.operacao = {
        estado: 'desconhecido', rotulo: '—', erro: null,
      };
      // A memória de operação TAMBÉM tem de cair (auditoria 01/12/2026):
      //   `Operacao.derivar` devolve a memória 'ligando' por VALIDADE_MS
      //   quando o estado chega 'parado'. Sem limpar aqui, depois de uma
      //   queda do WS o botão ficava preso em "ligando" e o clique seguinte
      //   mandava `parar` em vez de `ligar` — o operador não conseguia
      //   religar. Zerar a tela sem zerar a memória é meio conserto.
      memoriaOperacao.estado = null;
      memoriaOperacao.rotulo = null;
      memoriaOperacao.erro = null;
      memoriaOperacao.em = 0;
    }
    pintaOperacao();

    const el = $('cfg-ws-estado');
    if (el) {
      el.textContent = ligado ? `conectado · ${Estado.url}`
        : conectando ? `conectando… ${Estado.url}` : `desconectado · ${Estado.url}`;
      el.className = 'cfg-estado' + (ligado ? ' ok' : ' err');
    }
    Estado.sujo.status = true;
  }

  function conectar() {
    if (cliente) cliente.encerrar();
    Estado.url = cfg.ws;
    Estado.conexao = 'conectando';
    pintaConexao();

    cliente = new ClienteWS(cfg.ws, {
      politica: new PoliticaReconexao({ base: 2000, max: 30000 }),
      onMensagem: (frame) => {
        const leituraAntes = Estado.atual && Estado.atual.ponte;
        const ativoAntes = Estado.atual && Estado.atual.ativo;
        const erroAntes = Estado.atual && Estado.atual.ponteErro;
        const r = Estado.aplicar(frame);
        if (!r) return;
        // Repinta a faixa/pílulas quando o ESTADO DA LEITURA muda (não só o
        // WebSocket): senão a faixa de aviso fica com o texto do passado.
        if (Estado.conexao !== 'conectado'
            || leituraAntes !== Estado.atual.ponte
            || ativoAntes !== Estado.atual.ativo
            || erroAntes !== Estado.atual.ponteErro) {
          Estado.conexao = 'conectado';
          pintaConexao();
        }
      },
      onEstado: (e) => {
        if (e === 'desconectado') Estado.quedas++;
        Estado.conexao = e === 'conectando' ? 'conectando' : e;
        pintaConexao();
      },
      onLog: (t) => log(t),
    });
    cliente.conectar();
  }

  // ==================== paineis ====================
  function linhaBook(lado, item, maxVol) {
    const pct = maxVol > 0 ? Math.max(2, Math.round((item.v / maxVol) * 100)) : 0;
    const cor = lado === 'ask' ? 'var(--ask)' : 'var(--bid)';
    return `<div class="bl">
    <span class="bar" style="width:${pct}%;background:${cor}"></span>
    <span class="vol">${fmt(item.v)}</span>
    <span class="pr">${fmtP(item.p)}</span>
  </div>`;
  }

  // O ladder vem como [[lado, preco, volume], ...] sem niveis "slots": o que
  // existe e o que o core mandou. Separa por lado, ordena e corta nos 5 melhores,
  // que e o que o painel desenha (o bookmap e que mostra a profundidade toda).
  function pintaBook(e) {
    const asks = [], bids = [];
    for (const [l, p, v] of e.ladder || []) {
      if (l === 2) bids.push({ p, v }); else if (l === 1) asks.push({ p, v });
    }
    // melhor ask = menor preco; melhor bid = maior preco
    asks.sort((a, b) => a.p - b.p);
    bids.sort((a, b) => b.p - a.p);

    const niveis = 5;
    const asksTop = asks.slice(0, niveis).reverse();   // pior em cima, melhor perto do mid
    const bidsTop = bids.slice(0, niveis);

    const maxVol = Math.max(1, ...asksTop.map(x => x.v), ...bidsTop.map(x => x.v));
    $('asks').innerHTML = asksTop.map(x => linhaBook('ask', x, maxVol)).join('');
    $('bids').innerHTML = bidsTop.map(x => linhaBook('bid', x, maxVol)).join('');

    if (e.mid !== null && Number.isFinite(e.mid)) $('book-mid').textContent = fmtP(e.mid);
    else $('book-mid').textContent = '—';

    const bestAsk = asks.length ? asks[0].p : null;
    const bestBid = bids.length ? bids[0].p : null;
    $('book-spread').textContent = (bestAsk !== null && bestBid !== null)
      ? `spread ${fmtP(bestAsk - bestBid)} pts` : '—';

    const somaB = bidsTop.reduce((a, x) => a + x.v, 0);
    const somaA = asksTop.reduce((a, x) => a + x.v, 0);
    const obi = (somaA + somaB) > 0 ? (somaB - somaA) / (somaB + somaA) : 0;
    const obiEl = $('book-obi');
    obiEl.textContent = (obi >= 0 ? '+' : '') + obi.toFixed(3);
    obiEl.className = 'obi-val ' + (obi >= 0 ? 'pos' : 'neg');
  }

  function pintaPaineis() {
    const e = Estado.atual;
    if (!e) return;
    pintaBook(e);

    // posicao
    const pos = e.posicao;
    $('m-posicao').textContent = pos
      ? `${pos.direcao > 0 ? 'COMPRA' : 'VENDA'} @ ${fmt(pos.entrada)}`
      : 'fora';
    $('m-posicao').style.color = pos
      ? (pos.direcao > 0 ? 'var(--bid)' : 'var(--ask)') : 'var(--dim)';

    $('m-pernadas').textContent = fmt(e.pernadas);
    $('m-alvo').textContent = `${fmt(e.alvo)} / ${fmt(e.stop)}`;

    const s = e.stats || { n: 0, total: 0, acerto: 0 };
    $('m-trades').textContent = fmt(s.n);
    $('m-total').textContent = (s.total > 0 ? '+' : '') + fmt(s.total);
    $('m-total').style.color = s.n ? (s.total >= 0 ? 'var(--ok)' : 'var(--bad)') : 'var(--txt)';
    $('m-acerto').textContent = s.n ? s.acerto.toFixed(1) + '%' : '—';

    // ultimos trades
    const ts = $('trades-out');
    const lista = (e.trades || []).slice(-12).reverse();
    if (!lista.length) {
      ts.textContent = '— sem trades —';
      $('trades-status').textContent = '—';
    } else {
      const cab = 'entrada   saida     pnl    motivo   dur';
      const corpo = lista.map(t => [
        String(fmt(t.entrada)).padStart(7),
        String(fmt(t.saida)).padStart(7),
        ((t.pnl > 0 ? '+' : '') + fmt(t.pnl)).padStart(7),
        String(t.motivo || '—').padEnd(8),
        t.dur == null ? '—' : `${t.dur} s`,
      ].join(' ')).join('\n');
      ts.textContent = cab + '\n' + corpo;
      $('trades-status').textContent =
        `${s.n} trades · mediana ${fmt(s.mediana)} pts · σ ${e.sigma == null ? '—' : e.sigma}`;
    }

    pintaOperacao();

    // pilula de sessao: o que o core esta fazendo
    const ligada = !!pos || (s.n > 0 || (e.pernadas > 0 && Estado.sessao === 'ligada'));
    pilula('sessao', ligada, Estado.sessao, [
      `Sessão — ${pos ? 'em posição' : 'aguardando'}`,
      `${fmt(e.pernadas)} pernadas · alvo ${fmt(e.alvo)} · stop ${fmt(e.stop)}`,
      s.n ? `${s.n} trades · ${s.total > 0 ? '+' : ''}${fmt(s.total)} pts · ${s.acerto}% acerto`
          : 'nenhum trade fechado nesta sessão',
      `σ ${e.sigma == null ? '—' : e.sigma}`,
    ]);

    // pilula de latencia: idade da ultima mensagem
    const idade = Estado.ultimaMensagem ? Date.now() - Estado.ultimaMensagem : null;
    const ok = idade !== null && idade < 1000;
    pilula('latencia', ok, idade === null ? '—' : `${(idade / 1000).toFixed(1)} s`, [
      'Última mensagem',
      idade === null ? 'nenhuma ainda' : `há ${(idade / 1000).toFixed(1)} s`,
      'Push esperado a cada ~100 ms. Acima de 1 s indica core travado (não é a rede).',
    ]);
  }

  // ==================== grafico ====================
  let chartApi = null, candleSeries = null, volSeries = null;
  let bucketSeg = 60;
  let ultimoUpdateGrafico = 0;

  function initChart() {
    if (typeof LightweightCharts === 'undefined') {
      $('chart').innerHTML = '<div style="padding:20px;color:#e5484d">lightweight-charts não carregou</div>';
      return;
    }
    const el = $('chart');
    chartApi = LightweightCharts.createChart(el, {
      layout: {
        background: { color: 'transparent' },
        textColor: '#8894ab',
        fontFamily: "'JetBrains Mono', monospace",
        fontSize: 11,
      },
      grid: {
        vertLines: { color: 'rgba(34,43,61,.55)' },
        horzLines: { color: 'rgba(34,43,61,.55)' },
      },
      rightPriceScale: { borderColor: '#222b3d', scaleMargins: { top: 0.08, bottom: 0.30 } },
      timeScale: { borderColor: '#222b3d', timeVisible: true, secondsVisible: true },
      crosshair: {
        mode: 0,
        vertLine: { color: '#4f8cff', width: 1, style: 2, labelBackgroundColor: '#4f8cff' },
        horzLine: { color: '#4f8cff', width: 1, style: 2, labelBackgroundColor: '#4f8cff' },
      },
    });

    // lightweight-charts v5: addSeries(Tipo, opcoes). A API antiga
    // (addCandlestickSeries) foi removida e derrubava o boot silenciosamente.
    const { CandlestickSeries, HistogramSeries } = LightweightCharts;

    candleSeries = chartApi.addSeries(CandlestickSeries, {
      upColor: '#2fbf71', downColor: '#e5484d',
      borderUpColor: '#2fbf71', borderDownColor: '#e5484d',
      wickUpColor: '#2fbf71', wickDownColor: '#e5484d',
      priceFormat: { type: 'price', precision: 1, minMove: 0.5 },
    });

    volSeries = chartApi.addSeries(HistogramSeries, {
      priceFormat: { type: 'volume' },
      priceScaleId: 'vol',
    });
    chartApi.priceScale('vol').applyOptions({ scaleMargins: { top: 0.78, bottom: 0 } });

    const resize = () => {
      if (chartApi && el.clientWidth > 0) {
        chartApi.applyOptions({ width: el.clientWidth, height: el.clientHeight });
      }
    };
    new ResizeObserver(resize).observe(el);
    setTimeout(resize, 60);
  }

  function paraChart(lista) {
    const candles = [], vols = [];
    for (const c of lista) {
      candles.push({ time: c.time, open: c.open, high: c.high, low: c.low, close: c.close });
      const v = Math.max(1, Math.round(Math.abs(c.high - c.low) * 10 + 1));
      vols.push({
        time: c.time, value: v,
        color: c.close >= c.open ? 'rgba(47,191,113,.45)' : 'rgba(229,72,77,.45)',
      });
    }
    return { candles, vols };
  }

  function pintaGrafico() {
    if (!candleSeries) return;
    const lista = Estado.candles ? Estado.candles.lista : [];
    if (!lista.length) return;

    const serie = candleSeries.data();
    const precisaSet = serie.length === 0 || serie[serie.length - 1].time !== lista[lista.length - 1].time
      || serie[0].time !== lista[0].time;

    if (precisaSet) {
      const { candles, vols } = paraChart(lista);
      candleSeries.setData(candles);
      volSeries.setData(vols);
      // Encaixa o eixo no intervalo REAL dos dados (com o core fora do ar o
      // lightweight-charts ancora em "agora" e os candles ficam na borda).
      try {
        chartApi.timeScale().setVisibleLogicalRange({ from: -1, to: candles.length + 1 });
      } catch { /* versao sem setVisibleLogicalRange */ }
    } else {
      const u = lista[lista.length - 1];
      candleSeries.update({ time: u.time, open: u.open, high: u.high, low: u.low, close: u.close });
      const v = Math.max(1, Math.round(Math.abs(u.high - u.low) * 10 + 1));
      volSeries.update({
        time: u.time, value: v,
        color: u.close >= u.open ? 'rgba(47,191,113,.45)' : 'rgba(229,72,77,.45)',
      });
    }
    ultimoUpdateGrafico = Date.now();
  }

  function aplicaTimeframe(min, bucket, { salvar = true } = {}) {
    bucketSeg = bucket;
    Estado.trocarTimeframe(bucket);
    Estado.sujo.chart = true;
    [...$('tf').children].forEach(b => {
      const on = Number(b.dataset.bucket) === bucket;
      b.classList.toggle('on', on);
      if (on) $('tf-atual').textContent = b.textContent.trim();
    });
    if (salvar) { cfg.tf = `${min}:${bucket}`; salvaConfig(); }
  }

  $('tf').addEventListener('click', (e) => {
    const b = e.target.closest('button');
    if (!b) return;
    aplicaTimeframe(parseInt(b.dataset.min, 10), parseInt(b.dataset.bucket, 10));
  });
  // NOTA: o bookmap NAO acompanha o timeframe dos candles. "1 min" no grafico de
  // preco significa que cada candle dura 1 minuto — nao que a tela mostra 1
  // minuto de dados. Cada painel tem sua propria janela.

  // ==================== laco de pintura ====================
  // Um unico requestAnimationFrame. Cada painel respeita seu intervalo, e so
  // pinta se houver dado sujo — sem dado novo, custo zero.
  let rafAtivo = false;
  function tic() {
    rafAtivo = false;
    const agora = performance.now();
    const s = Estado.sujo;

    if (s.bm && agora - Estado.ultimoDesenho.bm >= cfg.bm) {
      Bookmap.desenhar(Estado);
      Estado.ultimoDesenho.bm = agora;
      s.bm = false;
    }
    if (s.painel && agora - Estado.ultimoDesenho.paineis >= cfg.paineis) {
      pintaPaineis();
      Estado.ultimoDesenho.paineis = agora;
      s.painel = false;
      s.book = false;
    }
    if (s.chart && agora - Estado.ultimoDesenho.chart >= cfg.grafico) {
      pintaGrafico();
      Estado.ultimoDesenho.chart = agora;
      s.chart = false;
    }
    // relogio da latencia: a pilula envelhece mesmo sem mensagem nova
    if (agora - (tic._lat || 0) >= 500) { tic._lat = agora; s.status = false; pintaPilulas(); }
  }
  function agenda() {
    if (rafAtivo) return;
    rafAtivo = true;
    raiz.requestAnimationFrame(tic);
  }

  function pintaPilulas() {
    // so as pilulas que dependem do relogio (latencia); o resto vem no painel
    const idade = Estado.ultimaMensagem ? Date.now() - Estado.ultimaMensagem : null;
    pilula('latencia', idade !== null && idade < 1000,
      idade === null ? '—' : `${(idade / 1000).toFixed(1)} s`);
  }

  // ==================== comandos ====================
  function enviar(cmd) {
    if (!cliente) return false;
    const ok = cliente.enviar(cmd);
    if (ok) {
      Estado.enviadas++;
      log('→ ' + JSON.stringify(cmd));
    } else {
      msg('sem conexão com o core', 'bad');
    }
    Estado.sujo.status = true;
    return ok;
  }

  // ---- operacao: um botao, um estado, vindo do core ----
  // `Estado.operacao` guarda o ultimo retrato (estado/rotulo/erro) e a
  // memoria do nucleo evita o botao voltar a "parado" no meio do clique
  // (o push que chega logo depois do envio ainda e o de antes).
  const memoriaOperacao = { estado: null, rotulo: null, erro: null, em: 0 };

  function pintaOperacao() {
    const btn = $('btn-operacao');
    if (!btn) return;
    const e = Estado.atual;
    if (Estado.conexao !== 'conectado' || !e) {
      btn.dataset.estado = 'parado';
      btn.classList.remove('real');
      btn.title = '';
      btn.setAttribute('data-tip', Estado.conexao === 'conectado'
        ? 'Aguardando o primeiro estado do core'
        : 'Sem conexão com o core — nada de ligar sem ver o que está acontecendo');
      if (btn.disabled) $('op-txt').textContent = '—';
      return;
    }
    const op = Operacao.derivar(e, Date.now(), memoriaOperacao);
    Estado.operacao = op;
    btn.dataset.estado = op.estado;
    btn.classList.toggle('real', op.estado === 'ligado' && e.modo === 'real');
    const modo = op.estado === 'ligado' ? (e.modo || 'paper') : 'paper';
    $('op-modo').textContent = modo;
    if (op.estado === 'ligado') $('op-txt').textContent = 'ligado';
    else if (op.estado === 'ligando') $('op-txt').textContent = 'ligando';
    else if (op.estado === 'falhou') $('op-txt').textContent = 'falhou';
    else $('op-txt').textContent = 'ligar';

    const tip = op.estado === 'ligado'
      ? [`Operação ligada em ${modo}`, 'Ponta: lendo o MT5. Regra: autorizada a decidir.',
         'Clique para parar (fecha as conexões com o MT5).']
      : op.estado === 'ligando'
        ? ['Ligando: abrindo as conexões com o MT5', 'O botão vira "ligado" quando o core confirmar.']
        : op.estado === 'falhou'
          ? ['A ponte não ligou', op.erro || 'motivo não informado',
             'O MT5 está no ar? Clique para tentar de novo.']
          : ['Ligar: abre a leitura do MT5 e autoriza a estratégia (paper)',
             'Shift+clique liga em modo REAL (pede CONFIRMO)'];
    btn.setAttribute('data-tip', tip.join('\n'));
    btn.setAttribute('aria-label',
      op.estado === 'ligado' ? 'Parar a operação' : 'Ligar a operação');
    // quando falhou, o motivo também aparece na area de mensagem do header
    if (op.estado === 'falhou' && op.erro) msg('ponte: ' + op.erro, 'bad');
  }

  // Clique normal = PAPER. Modo REAL so com Shift no clique E a palavra CONFIRMO:
  // um acidente de mouse nao pode virar ordem em conta real. O servidor tambem
  // recusa 'real' sem confirmacao — a barreira existe nos dois lados.
  function ligarInterativo(querReal) {
    let modo = 'paper', confirmacao;
    if (querReal) {
      const txt = raiz.prompt('MODO REAL: o robô vai enviar ordens de verdade.\nDigite CONFIRMO para continuar:');
      if ((txt || '').trim().toUpperCase() !== 'CONFIRMO') {
        msg('modo real cancelado', 'bad');
        return false;
      }
      modo = 'real';
      confirmacao = 'CONFIRMO';
    }
    if (!enviar({ cmd: 'ligar', modo, confirmacao })) return false;
    // Otimista SO na tela, e por no maximo VALIDADE_MS: o estado real chega
    // no proximo push (o core leva ~1 s para abrir as duas conexoes).
    memoriaOperacao.estado = 'ligando';
    memoriaOperacao.rotulo = 'ligando';
    memoriaOperacao.erro = null;
    memoriaOperacao.em = Date.now();
    msg(`ligando em ${modo}…`, modo === 'real' ? 'bad' : 'ok');
    pintaOperacao();
    return true;
  }

  function desligarInterativo() {
    if (!enviar({ cmd: 'parar' })) return false;
    memoriaOperacao.estado = null;
    memoriaOperacao.em = 0;
    msg('parando…', 'ok');
    return true;
  }

  $('btn-operacao').onclick = (ev) => {
    if (Estado.conexao !== 'conectado') { msg('sem conexão com o core', 'bad'); return; }
    const estado = (Estado.operacao && Estado.operacao.estado) || 'parado';
    const acao = Operacao.acao(estado, !!ev.shiftKey);
    // Shift no clique quer REAL mesmo com a operação ligada: é a forma de
    // trocar paper -> real num clique (o comando antigo do toggle). Sem Shift,
    // ligado = parar.
    if (acao.cmd === 'parar') desligarInterativo();
    else ligarInterativo(acao.modo === 'real');
  };

  $('btn-limpar-log').onclick = () => { linhasLog.length = 0; $('log-out').textContent = ''; };

  // ==================== configuracoes ====================
  function abreConfig() {
    $('cfg-ws').value = cfg.ws;
    $('cfg-bm').value = String(cfg.bm);
    $('cfg-paineis').value = String(cfg.paineis);
    $('cfg-grafico').value = String(cfg.grafico);
    $('cfg-tf').value = cfg.tf;
    $('cfg-cols').value = String(cfg.cols);
    $('cfg-ws-estado').textContent = Estado.conexao === 'conectado' ? `conectado · ${Estado.url}`
      : `desconectado · ${Estado.url}`;
    $('cfg-ws-estado').className = 'cfg-estado' + (Estado.conexao === 'conectado' ? ' ok' : ' err');
    $('modal-config').classList.add('aberto');
    $('cfg-ws').focus();
  }
  function fechaConfig() { $('modal-config').classList.remove('aberto'); }

  function aplicarConfigDaTela() {
    const wsNovo = $('cfg-ws').value.trim();
    if (!/^wss?:\/\/.+/.test(wsNovo)) {
      const av = $('cfg-aviso');
      av.hidden = false;
      av.textContent = 'Endereço inválido. Use ws://host:porta (ou wss://).';
      return;
    }
    cfg.ws = wsNovo;
    cfg.bm = parseInt($('cfg-bm').value, 10) || CFG_PADRAO.bm;
    cfg.paineis = parseInt($('cfg-paineis').value, 10) || CFG_PADRAO.paineis;
    cfg.grafico = parseInt($('cfg-grafico').value, 10) || CFG_PADRAO.grafico;
    cfg.cols = parseInt($('cfg-cols').value, 10) || CFG_PADRAO.cols;

    const [min, buck] = String($('cfg-tf').value).split(':').map(Number);
    cfg.tf = `${min}:${buck}`;
    salvaConfig();

    Estado.redimensionarBuffer(cfg.cols);
    if (buck !== bucketSeg) aplicaTimeframe(min, buck, { salvar: false });
    fechaConfig();

    if (cfg.ws !== Estado.url || Estado.conexao !== 'conectado') {
      log('reconectando em ' + cfg.ws);
      conectar();
    }
  }

  $('btn-config').onclick = abreConfig;
  $('cfg-fechar').onclick = fechaConfig;
  $('cfg-cancelar').onclick = fechaConfig;
  $('cfg-salvar').onclick = aplicarConfigDaTela;
  $('modal-config').addEventListener('click', (e) => {
    if (e.target === $('modal-config')) fechaConfig();
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && $('modal-config').classList.contains('aberto')) fechaConfig();
  });

  // ==================== boot ====================
  raiz.__erros = [];
  raiz.addEventListener('error', (e) => {
    raiz.__erros.push(String(e.message));
    log('ERRO JS: ' + e.message);
  });
  raiz.addEventListener('unhandledrejection', (e) => {
    raiz.__erros.push(String(e.reason));
    log('PROMESSA REJEITADA: ' + e.reason);
  });

  function boot() {
    carregaConfig();
    Estado.url = cfg.ws;
    Estado.redimensionarBuffer(cfg.cols);

    initChart();
    Bookmap.init(Estado);
    Bookmap.definirJanela(cfg.bmMin);

    const [min, buck] = String(cfg.tf).split(':').map(Number);
    aplicaTimeframe(min || 30, buck || 60, { salvar: false });

    // O push acorda o laco; o fallback de 250 ms garante o relogio da latencia.
    setInterval(agenda, 250);

    log('cliente iniciado · ' + cfg.ws);
    pintaConexao();
    conectar();

    // backlog da conexao ate aqui, para o teste (CDP) saber quando olhar
    raiz.__ready = true;
    agenda();
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
  else boot();

  // Superficie de teste/diagnostico: o smoke test usa isso via CDP.
  raiz.App = {
    get operacao() { return Estado.operacao; },
    Estado, Bookmap,
    get cliente() { return cliente; },
    get frames() { return Bookmap.frames; },
    reconectar: conectar,
    enviar,
    cfg: () => cfg,
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
