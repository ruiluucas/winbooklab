// buffer.js — buffer circular de colunas do bookmap.
//
// O QUE GUARDA POR COLUNA (um snapshot do book)
//   ts, mid, celulas: array de [lado, preco, volume] SO dos niveis com volume
//   compra, venda: volume agressivo, se o core mandar
//
// POR QUE OBJETO POR COLUNA E NAO ARRAY TIPADO COLUNAR
//   O ring e escrito por inteiro a cada push (a coluna inteira e substituida) e o
//   desenho le uma janela de algumas centenas de colunas. Objeto ganha em
//   legibilidade; o custo real estava na query, que nao existe mais.
//
// CAPACIDADE: `capacidade` colunas. Quando enche, sobrescreve a mais velha.
// `total` cresce sem limite para o eixo de tempo nao confundir coluna com indice.
'use strict';

(function () {
  const _N = Nucleo._le('ponte');
  const contrato = _N._le('contrato');
  const { num } = contrato;

  class BufferColunas {
    constructor(capacidade = 2000) {
      this.capacidade = Math.max(2, capacidade | 0);
      this.cols = new Array(this.capacidade);
      this.inicio = 0;      // indice do ring da coluna mais velha
      this.total = 0;       // colunas ja inseridas, na vida do buffer
      this.descartes = 0;   // mensagens fora de ordem descartadas
      this.tsUltimo = -Infinity;
    }

    get tamanho() { return Math.min(this.total, this.capacidade); }

    vazio() { return this.tamanho === 0; }

    // indice logico (0 = mais velha) -> coluna
    em(i) {
      if (i < 0 || i >= this.tamanho) return null;
      return this.cols[(this.inicio + i) % this.capacidade] || null;
    }

    ultima() { return this.em(this.tamanho - 1); }

    // Insere um snapshot.
    // Descarta se: ts ausente/ invalido; ts repetido (mesmo snapshot); ts menor
    // que o ultimo (mensagem atrasada de reconexao).
    // ts IGUAL ao ultimo atualiza a coluna em vez de duplicar — o core manda
    // 10 msg/s e pode repetir o snapshot quando nada mudou.
    push(e) {
      if (!e || !Number.isFinite(e.ts)) return false;

      if (e.ts === this.tsUltimo) {
        const u = this.ultima();
        if (u) { this._aplica(u, e); return true; }
      }
      if (e.ts < this.tsUltimo) {
        this.descartes++;
        return false;
      }

      if (this.total >= this.capacidade) {
        this.cols[this.inicio] = this._nova(e);
        this.inicio = (this.inicio + 1) % this.capacidade;
      } else {
        this.cols[(this.inicio + this.total) % this.capacidade] = this._nova(e);
      }
      this.total++;
      this.tsUltimo = e.ts;
      return true;
    }

    _nova(e) {
      const col = { ts: e.ts, mid: null, celulas: [], compra: 0, venda: 0 };
      this._aplica(col, e);
      return col;
    }

    _aplica(col, e) {
      const cel = [];
      for (const [l, p, v] of e.ladder || []) {
        if (v > 0) cel.push([l, p, v]);       // volume 0 nao e parede
      }
      col.ts = e.ts;
      col.mid = num(e.mid);
      col.celulas = cel;
      if (e.volAgressivo) {
        col.compra = num(e.volAgressivo.compra, 0);
        col.venda = num(e.volAgressivo.venda, 0);
      }
    }

    // Faixa de preco de uma janela [tamanho-quantas, tamanho). Ignora mid: o mid
    // pode sair da faixa de niveis e esticar a escala.
    faixaPrecos(quantas = this.tamanho) {
      const n = Math.min(this.tamanho, Math.max(1, quantas));
      let lo = Infinity, hi = -Infinity;
      for (let i = this.tamanho - n; i < this.tamanho; i++) {
        const c = this.em(i);
        if (!c) continue;
        for (const [, p] of c.celulas) {
          if (p < lo) lo = p;
          if (p > hi) hi = p;
        }
      }
      if (!(lo < hi)) return null;
      return { lo, hi };
    }

    limpar() {
      this.cols = new Array(this.capacidade);
      this.inicio = 0;
      this.total = 0;
      this.descartes = 0;
      this.tsUltimo = -Infinity;
    }
  }

  // Converte um `estado` normalizado em coluna do ring.
  function deEstado(e) {
    return {
      ts: e.ts,
      mid: e.mid,
      ladder: contrato.ladder(e.ladder),
      volAgressivo: e.volAgressivo || null,
    };
  }

  _N._publica('buffer', { BufferColunas, deEstado });
})();
