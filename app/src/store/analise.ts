// analise.ts — o analisador local que o store não pode guardar.
//
// O store do zustand guarda o retrato do último frame; o agregador de candles e
// o ring de colunas são MUTÁVEIS e crescem. Guardar isso no store custaria
// cópia a 10 Hz. Vivem aqui, e o store recebe o resultado por referência.
//
// `derivarAnalise` é o único ponto que monta um frame: primeiro entra no ring e
// no agregador, depois devolve. `candles` e `colunas` são as MESMAS referências
// do núcleo — o React usa identidade para decidir se repinta, não conteúdo.
import { AgregadorCandles, type Candle } from '../nucleo/candles';
import { BufferColunas, deEstado, type Coluna } from '../nucleo/buffer';
import type { EstadoWS } from '../nucleo/tipos';
import type { ResultadoAnalise } from '../store/mercado';

/** Número finito, com fallback. O contrato pode mandar string ou null. */
const num = (v: unknown, padrao = 0): number => {
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : padrao
};

const MAX_CRU = 20000;

let agregador = new AgregadorCandles(60, 6000);
let buffer = new BufferColunas(2000);
let cru: [number, number][] = [];
// O ring é circular: copiar para array em todo frame seria 2000 refs a 10 Hz.
// Só remontamos quando o conteúdo muda de tamanho, e o bookmap recebe slice.
let colunasCache: readonly Coluna[] = [];

/** Troca o bucket e reconstrói do histórico cru (instantâneo, sem pedir nada). */
export function trocarBucket(bucketSeg: number): void {
  if (agregador.bucketSeg === bucketSeg) return;
  agregador = new AgregadorCandles(bucketSeg, 6000);
  agregador.reconstruir(cru);
}

/** Troca a capacidade do ring (configuração). Perde o que exceder. */
export function redimensionar(cols: number): void {
  if (buffer.capacidade === cols) return;
  buffer = new BufferColunas(cols);
  colunasCache = [];
}

/** Espelho do ring na ordem de desenho (mais velha → mais nova). */
function colunasDoRing(): readonly Coluna[] {
  const n = buffer.tamanho;
  if (colunasCache.length !== n) {
    const lista: Coluna[] = [];
    for (let i = 0; i < n; i++) {
      const c = buffer.em(i);
      if (c) lista.push(c);
    }
    colunasCache = lista;
  } else {
    // Mesmo tamanho, mas as posições rolaram: atualiza no lugar (sem alocar).
    const lista = colunasCache as Coluna[];
    for (let i = 0; i < n; i++) {
      const c = buffer.em(i);
      if (c) lista[i] = c;
    }
  }
  return colunasCache;
}

export function limparAnalise(): void {
  agregador.limpar();
  buffer.limpar();
  cru = [];
  colunasCache = [];
}

/**
 * Volume agressivo do segundo corrente, em contratos. `null` = core antigo.
 *
 * SOMA compra + venda do balde do segundo no `volPorSegundo`. É o mesmo dado
 * que a faixa lateral usa — fonte única, sem inventar.
 *
 * POR QUE NÃO SOMAR A JANELA MÓVEL (`volAgressivo`)
 *   `volAgressivo` é uma janela deslizante: somar disso a cada mensagem
 *   contaria o mesmo contrato várias vezes (a janela repete). O balde por
 *   segundo é discreto e cada contrato aparece uma vez.
 */
export function volumeDoSegundo(e: EstadoWS): number | null {
  if (!e.volPorSegundo || !e.volPorSegundo.length) return null
  const seg = Math.floor(e.ts)
  let lo = 0
  let hi = e.volPorSegundo.length - 1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    const [s] = e.volPorSegundo[mid]
    if (s === seg) {
      const [, compra, venda] = e.volPorSegundo[mid]
      return num(compra, 0) + num(venda, 0)
    }
    if (s < seg) lo = mid + 1
    else hi = mid - 1
  }
  // NÃO ACHOU O SEGUNDO -> "não sei", nunca zero (05/12/2026).
  //
  //   Zero AFIRMA "nenhum negócio neste segundo". Quando o segundo não está
  //   na janela, a afirmação é falsa: o dado só não chegou ainda.
  //
  //   Medido em produção: o `ts` do frame vem ~3 s à frente do último bucket
  //   publicado de `volPorSegundo` (frame 1796387280 vs último bucket
  //   1796387277). Com o `return 0` de antes, TODO candle saía com volume 0,
  //   o histograma ficava vazio e a legenda dizia "vol: indisponível" —
  //   mesmo com o core mandando 298 buckets com centenas de contratos.
  //
  //   Quem lê isto não pode "corrigir" para 0: a distinção entre "sei que foi
  //   zero" e "não sei" é o que faz o gráfico ser honesto.
  return null
}

export function derivarAnalise(e: EstadoWS): { r: ResultadoAnalise; colunas: readonly Coluna[] } {
  // VOLUME REAL NO CANDLE (auditoria 04/12/2026 — P0)
  //   Antes: `push(e.ts, e.mid)` e o gráfico derivava volume de high/low.
  //   Agora o volume agressivo do segundo entra junto — é o único dado do
  //   contrato que representa contrato negociado.
  const r = e.mid !== null && Number.isFinite(e.mid)
    ? agregador.push(e.ts, e.mid, volumeDoSegundo(e))
    : null;
  if (e.mid !== null && Number.isFinite(e.mid)) {
    cru.push([e.ts, e.mid]);
    if (cru.length > MAX_CRU) cru.splice(0, cru.length - MAX_CRU);
  }
  buffer.push(deEstado(e));
  const candles: readonly Candle[] = agregador.lista;
  return {
    r: { estado: e, mid: e.mid, candles, novoCandle: r?.novo === true },
    colunas: colunasDoRing(),
  };
}
