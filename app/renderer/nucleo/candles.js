// candles.js — agrega os snapshots do WS em candles por tempo.
//
// POR QUE NAO PEDIR CANDLES AO SERVIDOR
//   O contrato so empurra `mid` a cada ~100 ms. Um candle e uma conta sobre esses
//   mid's: abertura, maxima, minima e fechamento por balde de tempo. Fazer isso no
//   cliente elimina a query que era o gargalo e permite trocar de timeframe
//   instantaneamente, sem pedir nada a ninguem.
//
// PRECO: usa MID (media bid/ask), nao o ultimo negocio. O contrato nao entrega
// tick a tick; se um dia entregar, push(ts, preco) aceita qualquer preco.
//
// SAIDA ja no formato do lightweight-charts: {time (s), open, high, low, close}.
'use strict';

(function () {
  const _N = Nucleo._le('ponte');

  class AgregadorCandles {
    // bucketSeg: duracao do candle em segundos (15, 60, 300...)
    // maxCandles: quantos candles guardar
    constructor(bucketSeg = 60, maxCandles = 2000) {
      this.bucketSeg = Math.max(1, bucketSeg | 0);
      this.max = Math.max(2, maxCandles | 0);
      this.lista = [];        // ordem crescente de time
    }

    get tamanho() { return this.lista.length; }
    get primeiro() { return this.lista[0] || null; }
    get ultimo() { return this.lista[this.lista.length - 1] || null; }

    // time do balde a que pertence o instante ts (epoch em segundos)
    baldeDe(ts) { return Math.floor(ts / this.bucketSeg) * this.bucketSeg; }

    // Recebe um preco no instante ts (s). Devolve {novo, candle} ou null se a
    // mensagem estava atrasada (nao reescreve candle fechado).
    push(ts, preco) {
      if (!Number.isFinite(ts) || !Number.isFinite(preco)) return null;
      const time = this.baldeDe(ts);
      const u = this.ultimo;

      if (!u || time > u.time) {
        const c = { time, open: preco, high: preco, low: preco, close: preco };
        this.lista.push(c);
        if (this.lista.length > this.max) this.lista.splice(0, this.lista.length - this.max);
        return { novo: true, candle: c };
      }
      if (time === u.time) {
        if (preco > u.high) u.high = preco;
        if (preco < u.low) u.low = preco;
        u.close = preco;
        return { novo: false, candle: u };
      }
      return null;
    }

    // Reconstroi tudo a partir de uma lista ja ordenada de [ts, preco]. Usado ao
    // trocar de timeframe: o buffer guarda o historico cru.
    reconstruir(pontos) {
      this.lista = [];
      for (const [ts, preco] of pontos || []) this.push(ts, preco);
      return this.lista;
    }

    limpar() { this.lista = []; }
  }

  _N._publica('candles', { AgregadorCandles });
})();
