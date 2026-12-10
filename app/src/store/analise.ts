

import { AgregadorCandles, type Candle } from '../nucleo/candles';
import { BufferColunas, deEstado, type Coluna } from '../nucleo/buffer';
import type { EstadoWS } from '../nucleo/tipos';
import type { ResultadoAnalise } from '../store/mercado';

const num = (v: unknown, padrao = 0): number => {
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : padrao
};

const MAX_CRU = 20000;

let agregador = new AgregadorCandles(60, 6000);
let buffer = new BufferColunas(2000);
let cru: [number, number][] = [];

let colunasCache: readonly Coluna[] = [];

export function trocarBucket(bucketSeg: number): void {
  if (agregador.bucketSeg === bucketSeg) return;
  agregador = new AgregadorCandles(bucketSeg, 6000);
  agregador.reconstruir(cru);
}

export function redimensionar(cols: number): void {
  if (buffer.capacidade === cols) return;
  buffer = new BufferColunas(cols);
  colunasCache = [];
}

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

  return null
}

export function derivarAnalise(e: EstadoWS): { r: ResultadoAnalise; colunas: readonly Coluna[] } {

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
