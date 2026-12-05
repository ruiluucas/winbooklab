/**
 * Runner da estrategia A9 dentro do app.
 *
 * Le o book e a fita do banco (que o coletor alimenta) e decide entrada/saida
 * pela mesma logica do paper a9.py:
 *
 *   alvo = p60 das amplitudes de pernada do dia
 *   stop = p30 das amplitudes de pernada do dia
 *   entrada quando o mid esta na beirada de uma zona E ha agressao >= 1.5x
 *   uma posicao por vez
 *
 * Dois modos:
 *   paper  -> registra o trade, calcula P&L, NAO envia ordem. Default.
 *   real   -> envia ordem pelo MT5 via ponte RPyC. Exige confirmacao explicita.
 *
 * Por que ler do banco e nao da ponte: o coletor ja grava book e tick a 8-9
 * snap/s com latencia de milissegundos. Ler do banco evita uma segunda conexao
 * RPyC concorrente com o coletor, que e a fonte de dados real. Se o coletor
 * parar, a estrategia para junto — o que e correto, porque sem dado nao ha
 * sinal.
 */
'use strict';

const { EventEmitter } = require('events');

const TICK = 5;
const CAMPO = 2 * TICK;          // distancia da borda para considerar "no nivel"
const ALVO_PCT = 60;
const STOP_PCT = 30;
const CUSTO = 7.5;               // pts por round trip (spread + corretagem)
const JAN_MEMORIA = 6000;        // snaps na memoria (~10 min)
const FILTRO_ZIG = 50;           // amplitude minima de pernada

/** lab.psql devolve texto com colunas separadas por '|', uma linha por registro. */
function linhas(out) {
  if (!out) return [];
  return out.split('\n').filter(l => l.trim()).map(l => l.split('|'));
}

function pct(arr, p) {
  if (!arr.length) return null;
  const s = [...arr].sort((a, b) => a - b);
  const k = (s.length - 1) * (p / 100);
  const lo = Math.floor(k), hi = Math.ceil(k);
  return lo === hi ? s[lo] : s[lo] + (s[hi] - s[lo]) * (k - lo);
}

/** Amplitudes de pernada por zigzag: devolve |pivo - pivo anterior|. */
function zigzag(mid, limiar) {
  if (mid.length < 3) return [];
  const pivos = [];
  // CORRIGIDO em 21/11/2026: era `let tend = 0` com `if (tend >= 0)`, o que
  // fazia as DUAS seções rodarem na mesma barra enquanto tend==0 (o ramo de
  // baixa rebaixava o extremo em toda barra de alta). O Python corrigido
  // (`winbookcore/dominio/a9.py`) usa `tend = 1` / `tend > 0` e produz 339
  // pernadas contra 245 do defeituoso no mesmo dia. Como `dominio/a9.py` é a
  // fonte de verdade oficial desde 21/11/2026, a referência JS acompanha.
  let tend = 1, ext = mid[0];
  for (let i = 1; i < mid.length; i++) {
    const v = mid[i];
    if (tend > 0) {
      if (v > ext) ext = v;
      else if (ext - v >= limiar) { pivos.push(ext); tend = -1; ext = v; }
    }
    if (tend <= 0) {
      if (v < ext) ext = v;
      else if (v - ext >= limiar) { pivos.push(ext); tend = 1; ext = v; }
    }
  }
  const amps = [];
  for (let i = 1; i < pivos.length; i++) {
    const d = Math.abs(pivos[i] - pivos[i - 1]);
    if (d > 0) amps.push(d);
  }
  return amps;
}

/** Zonas: precos onde o mid passou tempo acima da media (densidade de tempo). */
function zonasDe(mids) {
  if (!mids.length) return [];
  const cont = new Map();
  for (const m of mids) {
    const p = Math.round(m / TICK) * TICK;
    cont.set(p, (cont.get(p) || 0) + 1);
  }
  const vals = [...cont.values()];
  const media = vals.reduce((a, b) => a + b, 0) / vals.length;
  const fortes = [...cont.entries()]
    .filter(([, n]) => n > media * 1.5)
    .map(([p]) => p)
    .sort((a, b) => a - b);
  const zonas = [];
  let atual = [];
  for (const p of fortes) {
    if (atual.length && p - atual[atual.length - 1] > TICK * 2) {
      zonas.push([Math.min(...atual), Math.max(...atual)]);
      atual = [];
    }
    atual.push(p);
  }
  if (atual.length) zonas.push([Math.min(...atual), Math.max(...atual)]);
  return zonas.filter(([lo, hi]) => hi - lo >= TICK * 2);
}

class Runner extends EventEmitter {
  constructor(lab, opcoes = {}) {
    super();
    this.lab = lab;
    this.modo = opcoes.modo === 'real' ? 'real' : 'paper';
    this.ativo = false;
    this.timer = null;
    this.mids = [];               // janela curta: usada para zonas
    this.midsDia = [];            // dia inteiro: usado para o zigzag (pernadas)
    this.ticks = [];              // {t, vol, lado}
    this.posicao = null;
    this.trades = [];
    this.zonas = [];
    this.pernadas = [];
    this.ultimoErro = null;
    this.ultimoMid = null;
  }

  estado() {
    const pnls = this.trades.map(t => t.pnl);
    const acertos = pnls.filter(x => x > 0).length;
    return {
      ativo: this.ativo,
      modo: this.modo,
      mid: this.ultimoMid,
      zonas: this.zonas.length,
      pernadas: this.pernadas.length,
      pernada_mediana: this.pernadas.length ? Math.round(pct(this.pernadas, 50)) : null,
      alvo: this.pernadas.length ? Math.round(pct(this.pernadas, ALVO_PCT)) : null,
      stop: this.pernadas.length ? Math.round(pct(this.pernadas, STOP_PCT)) : null,
      posicao: this.posicao,
      trades: this.trades.slice(-30),
      stats: {
        n: pnls.length,
        total: +pnls.reduce((a, b) => a + b, 0).toFixed(1),
        mediana: pnls.length ? +pct(pnls, 50).toFixed(1) : null,
        acerto: pnls.length ? +((acertos / pnls.length) * 100).toFixed(1) : null,
      },
      erro: this.ultimoErro,
    };
  }

  async iniciar() {
    if (this.ativo) return { ok: true, msg: 'ja rodando em ' + this.modo };
    this.ativo = true;
    this.ultimoErro = null;

    // Aquecimento: carrega o mid do dia para o zigzag ter base. Sem isso o
    // runner fica cego até acumular ~6000 snaps por conta própria (~12 min).
    try {
      const hist = await this.lab.psql(`
        WITH s AS (
          SELECT ts, max(CASE WHEN lado=2 THEN preco END) bid,
                     min(CASE WHEN lado=1 THEN preco END) ask
          FROM book WHERE ts >= current_date GROUP BY ts
        ) SELECT (bid+ask)/2.0 AS mid FROM s
          WHERE bid IS NOT NULL AND ask IS NOT NULL ORDER BY ts`);
      const mids = linhas(hist.out).map(c => +c[0]).filter(Number.isFinite);
      this.mids = mids.slice(-JAN_MEMORIA);
      // o zigzag de 50 pts so encontra pernadas quando olha o dia: num trecho
      // de 6000 snaps o preco pode ficar 400 pts preso e nao haver nenhuma
      // pernada. Calcular o percentil no dia inteiro e o que o backtest faz.
      this.midsDia = mids.slice(-120000);
      this.emit('log', `aquecido com ${this.mids.length} snaps do dia`);
    } catch (e) {
      this.emit('log', 'sem historico: ' + e.message);
    }

    this.loop();
    return { ok: true, msg: `rodando em ${this.modo}` };
  }

  parar() {
    this.ativo = false;
    if (this.timer) clearTimeout(this.timer);
    this.timer = null;
    return { ok: true, msg: 'parado' };
  }

  async loop() {
    if (!this.ativo) return;
    try {
      await this.passo();
    } catch (e) {
      this.ultimoErro = e.message;
    }
    if (this.ativo) this.timer = setTimeout(() => this.loop(), 1000);
  }

  async passo() {
    // mid mais recente (1s)
    const r = await this.lab.psql(`
      WITH s AS (
        SELECT ts, max(CASE WHEN lado=2 THEN preco END) bid,
                   min(CASE WHEN lado=1 THEN preco END) ask
        FROM book WHERE ts >= now() - interval '30 seconds' GROUP BY ts
      ) SELECT ts, (bid+ask)/2.0 AS mid FROM s
        WHERE bid IS NOT NULL AND ask IS NOT NULL ORDER BY ts DESC LIMIT 1`);
    const lm = linhas(r.out);
    if (!lm.length) return;
    const mid = +lm[0][1];
    if (!Number.isFinite(mid)) return;
    this.ultimoMid = mid;

    const ultM = this.mids[this.mids.length - 1];
    if (ultM !== mid) { this.mids.push(mid); this.midsDia.push(mid); }
    if (this.mids.length > JAN_MEMORIA) this.mids.shift();
    if (this.midsDia.length > 200000) this.midsDia.shift();

    // agressao dos ultimos 30s
    const t = await this.lab.psql(`
      SELECT lado, sum(volume) AS v FROM tick
      WHERE ts >= now() - interval '30 seconds' AND lado IS NOT NULL
      GROUP BY lado`);
    let comp = 0, vend = 0;
    for (const c of linhas(t.out)) {
      if (+c[0] === 1) comp = +c[1];
      else if (+c[0] === -1) vend = +c[1];
    }

    this.zonas = zonasDe(this.mids);
    this.pernadas = zigzag(this.midsDia, FILTRO_ZIG);

    if (this.posicao) {
      this.gerencia(mid);
    } else if (this.pernadas.length >= 8) {
      this.procuraEntrada(mid, comp, vend);
    }
    this.emit('estado', this.estado());
  }

  procuraEntrada(mid, comp, vend) {
    if (comp + vend < 50) return;
    const alvo = pct(this.pernadas, ALVO_PCT);
    const stop = pct(this.pernadas, STOP_PCT);
    if (!alvo || !stop) return;

    for (const [lo, hi] of this.zonas) {
      const naHi = Math.abs(mid - hi) <= CAMPO;
      const naLo = Math.abs(mid - lo) <= CAMPO;
      if (!naHi && !naLo) continue;

      let dir = 0;
      // bateu na borda de cima com compra agressiva -> compra
      if (naHi && comp >= vend * 1.5) dir = 1;
      else if (naLo && vend >= comp * 1.5) dir = -1;
      if (!dir) continue;

      this.posicao = {
        abre: Date.now(),
        entrada: mid,
        direcao: dir,
        borda: naHi ? hi : lo,
        alvo,
        stop,
        alvoPreco: mid + dir * alvo,
        stopPreco: mid - dir * stop,
      };
      this.emit('log',
        `ENTRADA ${dir > 0 ? 'COMPRA' : 'VENDA'} @ ${mid} | alvo ${Math.round(alvo)} stop ${Math.round(stop)} | compra ${comp} venda ${vend}`);
      if (this.modo === 'real') this.enviaOrdem('entrada', dir, 1, mid);
      return;
    }
  }

  gerencia(mid) {
    const p = this.posicao;
    const av = (mid - p.entrada) * p.direcao;
    let bruto = null, motivo = null;
    if (av >= p.alvo) { bruto = p.alvo; motivo = 'alvo'; }
    else if (av <= -p.stop) { bruto = -p.stop; motivo = 'stop'; }
    if (bruto === null) return;

    const pnl = bruto - CUSTO;
    this.trades.push({
      entrada: p.entrada, saida: mid, direcao: p.direcao,
      bruto, pnl: +pnl.toFixed(1), motivo,
      abre: p.abre, fecha: Date.now(),
      dur: Math.round((Date.now() - p.abre) / 1000),
    });
    this.posicao = null;
    this.emit('log', `SAIDA ${motivo.toUpperCase()} @ ${mid} | bruto ${bruto.toFixed(0)} | liq ${pnl.toFixed(1)}`);
    if (this.modo === 'real') this.enviaOrdem('saida', p.direcao, 1, mid);
  }

  /**
   * Envia ordem ao MT5 pela ponte. SO executa em modo real.
   *
   * A ponte expoe o modulo MetaTrader5 por RPyC. O formato do request segue
   * a API do MT5: action=TRADE_ACTION_DEAL, type=ORDER_TYPE_BUY/SELL.
   * Devolve o ticket ou registra o erro — nunca lanca, para nao derrubar o loop.
   */
  async enviaOrdem(etapa, direcao, volume, preco) {
    if (this.modo !== 'real') return { ok: false, msg: 'modo paper' };
    try {
      const rpyc = require('rpyc');
      const conn = rpyc.connect('127.0.0.1', 18812);
      const mt5 = conn.root.getModule('MetaTrader5');
      const tipo = direcao > 0 ? 0 : 1;   // ORDER_TYPE_BUY / SELL
      const req = {
        action: 1,                         // TRADE_ACTION_DEAL
        symbol: 'WINZ26',
        volume,
        type: tipo,
        price: preco,
        deviation: 20,
        magic: 20261118,
        comment: 'a9-' + etapa,
        type_time: 0,
        type_filling: 2,                   // IOC
      };
      const res = conn.root.orderSend(req);
      conn.close();
      this.emit('log', `ORDEM ${etapa} enviada: retcode=${res && res.retcode}`);
      return { ok: true, res };
    } catch (e) {
      this.emit('log', `ERRO ao enviar ordem ${etapa}: ${e.message}`);
      return { ok: false, msg: e.message };
    }
  }
}

module.exports = { Runner, zigzag, zonasDe, pct, TICK, CAMPO, ALVO_PCT, STOP_PCT, CUSTO };
