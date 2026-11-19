// contrato.js — normaliza o que o core manda pelo WebSocket.
//
// POR QUE ISTO EXISTE
//   O renderer nao pode confiar no formato do servidor: campo faltando, null no
//   lugar do objeto, numero como string (JSON do Python serializa Decimal assim)
//   sao todos plausiveis. Normalizar num so lugar deixa o resto do app escrito
//   contra um formato estavel, e o mesmo codigo roda no Node para teste.
//
// ESCOPO: cada arquivo de nucleo roda como <script> comum, entao `const` de topo
// seria global de script — dois modulos com o mesmo nome de variavel quebrariam
// com "already declared". A IIFE da a cada arquivo seu proprio escopo.
'use strict';

(function () {
  const _N = Nucleo._le('ponte');

  const LADO_BID = 2;
  const LADO_ASK = 1;

  // Number(null) === 0 e Number('') === 0: null/'' viram 0 em vez de "ausente",
  // e um preco 0 entra no grafico como se fosse dado. Vazio e ausente, nao zero.
  function num(v, padrao = null) {
    if (v === null || v === undefined || v === '') return padrao;
    const n = typeof v === 'number' ? v : Number(v);
    return Number.isFinite(n) ? n : padrao;
  }

  // lado pode vir como 'bid'/'ask', 1/2 ou 'B'/'A'. Sempre sai 1=ask, 2=bid.
  function lado(v) {
    if (v === 2 || v === 'bid' || v === 'B' || v === 'b' || v === 'compra') return LADO_BID;
    if (v === 1 || v === 'ask' || v === 'A' || v === 'a' || v === 'venda') return LADO_ASK;
    return 0;
  }

  // ladder: [[lado, preco, volume], ...] normalizado. Ordem preservada (o
  // servidor decide a ordem; o cliente so desenha).
  function ladder(bruto) {
    if (!Array.isArray(bruto)) return [];
    const saida = [];
    for (const item of bruto) {
      if (!Array.isArray(item) || item.length < 3) continue;
      const l = lado(item[0]);
      const p = num(item[1]);
      const v = num(item[2]);
      if (!l || p === null || v === null) continue;
      saida.push([l, p, v]);
    }
    return saida;
  }

  // Texto opcional: '' e ausente viram `padrao`; nunca vira 'undefined'.
  function texto(v, padrao = null) {
    if (v === null || v === undefined) return padrao;
    const t = String(v).trim();
    return t === '' ? padrao : t;
  }

  // ponte pode vir como boolean (contrato atual), texto (legado) ou ausente.
  // Retorna booleano; `false` = não está lendo.
  function ponte(v, estado) {
    if (v === true) return true;
    if (v === false) return false;
    const t = texto(estado != null ? estado : (typeof v === 'string' ? v : null), null);
    return t === 'ligada' || t === 'ligando';
  }

  function zonas(bruto) {
    if (!Array.isArray(bruto)) return [];
    const saida = [];
    for (const z of bruto) {
      if (!Array.isArray(z) || z.length < 2) continue;
      const lo = num(z[0]);
      const hi = num(z[1]);
      if (lo === null || hi === null) continue;
      saida.push(lo <= hi ? [lo, hi] : [hi, lo]);
    }
    return saida;
  }

  function trade(t) {
    if (!t || typeof t !== 'object') return null;
    return {
      entrada: num(t.entrada),
      saida: num(t.saida),
      pnl: num(t.pnl),
      motivo: t.motivo == null ? '' : String(t.motivo),
      dur: num(t.dur),
    };
  }

  function stats(s) {
    const o = s && typeof s === 'object' ? s : {};
    return {
      n: num(o.n, 0),
      total: num(o.total, 0),
      mediana: num(o.mediana, 0),
      acerto: num(o.acerto, 0),
    };
  }

  function posicao(p) {
    if (!p || typeof p !== 'object') return null;
    const entrada = num(p.entrada);
    if (entrada === null) return null;
    return {
      entrada,
      direcao: num(p.direcao, 0),
      alvoPreco: num(p.alvoPreco),
      stopPreco: num(p.stopPreco),
    };
  }

  function mids(bruto) {
    if (!Array.isArray(bruto)) return [];
    const saida = [];
    for (const m of bruto) {
      const n = num(m);
      if (n !== null) saida.push(n);
    }
    return saida;
  }

  // Payload -> objeto interno. null quando a mensagem nao presta.
  // Aceita o envelope inteiro ({tipo, dados}) ou so `dados`, porque as duas formas
  // aparecem no codigo (onMensagem entrega o frame cru; testes montam so o dado).
  // `ts` ausente/invalido = mensagem descartada: sem tempo nao ha coluna.
  function estado(msg) {
    if (!msg || typeof msg !== 'object') return null;
    const d = (msg.dados && typeof msg.dados === 'object') ? msg.dados : msg;
    const ts = num(d.ts);
    if (ts === null) return null;
    return {
      ts,
      mid: num(d.mid),
      ladder: ladder(d.ladder),
      zonas: zonas(d.zonas),
      pernadas: num(d.pernadas, 0),
      alvo: num(d.alvo),
      stop: num(d.stop),
      posicao: posicao(d.posicao),
      trades: Array.isArray(d.trades) ? d.trades.map(trade).filter(Boolean) : [],
      stats: stats(d.stats),
      sigma: num(d.sigma),
      // Estado da operação. `ativo` = regra autorizada a decidir; `ponte` =
      // LIGA/DESLIGA a leitura do MT5 (o core publica boolean; versões antigas
      // publicavam texto). `ponte_estado` traz o detalhe quando existe.
      // O botão do app só mostra "ligado" quando os dois concordam.
      ativo: d.ativo === true,
      modo: texto(d.modo, 'paper').toLowerCase(),
      ponte: ponte(d.ponte, d.ponte_estado),
      ponteErro: texto(d.ponte_erro, null),
      // extensao opcional: o contrato base nao manda volume agressivo
      volAgressivo: d.volAgressivo && typeof d.volAgressivo === 'object'
        ? { compra: num(d.volAgressivo.compra, 0), venda: num(d.volAgressivo.venda, 0) }
        : null,
    };
  }

  // Envelope cru -> {tipo, dados}. Objetos sem tipo valido sao rejeitados.
  function envelope(bruto) {
    let m = bruto;
    if (typeof bruto === 'string') {
      try { m = JSON.parse(bruto); } catch { return null; }
    }
    if (!m || typeof m !== 'object') return null;
    const tipo = m.tipo || m.type;
    if (tipo !== 'estado') return null;
    const dados = estado(m);
    if (!dados) return null;          // envelope com payload invalido nao e evento
    return { tipo, dados };
  }

  _N._publica('contrato', {
    num, texto, ponte, lado, ladder, zonas, trade, stats, posicao, mids, estado, envelope,
    LADO_ASK, LADO_BID,
  });
})();
