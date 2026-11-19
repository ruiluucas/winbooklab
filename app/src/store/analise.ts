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

export function derivarAnalise(e: EstadoWS): { r: ResultadoAnalise; colunas: readonly Coluna[] } {
  const r = e.mid !== null && Number.isFinite(e.mid) ? agregador.push(e.ts, e.mid) : null;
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
