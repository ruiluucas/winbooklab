

import type { Coluna } from './Bookmap.tipos';

export const mL = 8;
export const mR = 68;
export const mT = 8;
export const mB = 24;
export const FRAC_VOL = 0.18;
export const TICK = 5;

export interface Geometria {
  gwT: number;
  ghT: number;
  ghVol: number;
  gh: number;
  yVol: number;
}

export function geometria(w: number, h: number): Geometria {
  const gwT = Math.max(1, w - mL - mR);
  const ghT = Math.max(1, h - mT - mB);
  const ghVol = Math.round(ghT * FRAC_VOL);
  const gh = Math.max(1, ghT - ghVol - 6);
  return { gwT, ghT, ghVol, gh, yVol: mT + gh + 6 };
}

export interface Janela {
  i0: number;
  i1: number;
  base: number;
  n: number;
  total: number;
}

export function janela(
  total: number,
  nJanela: number,
  zoomCols: number | null,
  panCol: number,
): Janela {
  if (!total) return { i0: 0, i1: 0, base: 0, n: 0, total: 0 };
  const base = Math.max(0, total - nJanela);
  const disponiveis = Math.max(1, total - base);
  const visiveis = Math.max(1, Math.min(disponiveis, zoomCols || disponiveis));
  const i1Fim = Math.min(total, base + visiveis);
  const i0 = Math.max(0, Math.min(base, i1Fim - visiveis - Math.max(0, panCol)));
  const i1 = Math.min(total, i0 + visiveis);
  return { i0, i1, base, n: i1 - i0, total };
}

export function colunasDaJanela(colunas: Coluna[], minutos: number): number {
  const n = colunas.length;
  if (n < 2) return n;
  const t0 = colunas[0].ts;
  const t1 = colunas[n - 1].ts;
  const span = t1 - t0;
  if (!(span > 0)) return n;
  const porSeg = (n - 1) / span;
  return Math.min(n, Math.max(2, Math.round(minutos * 60 * porSeg)));
}

export function faixaPreco(colunas: Coluna[]): { pMin: number; pMax: number } {
  let pMin = Infinity;
  let pMax = -Infinity;
  for (const c of colunas) for (const [, p] of c.celulas) {
    if (p < pMin) pMin = p;
    if (p > pMax) pMax = p;
  }
  if (!(pMin < pMax)) { pMin -= 10; pMax += 10; }
  return {
    pMin: Math.floor(pMin / TICK) * TICK,
    pMax: Math.ceil(pMax / TICK) * TICK,
  };
}

export function faixaSimples(cols: Coluna[]): { pMin: number; pMax: number } {
  let lo = Infinity;
  let hi = -Infinity;
  for (const c of cols) for (const [, p] of c.celulas) {
    if (p < lo) lo = p;
    if (p > hi) hi = p;
  }
  if (!(lo < hi)) { lo -= 10; hi += 10; }
  return { pMin: Math.floor(lo / TICK) * TICK, pMax: Math.ceil(hi / TICK) * TICK };
}

