

import { colunasDaJanela, geometria, janela, mL } from './Bookmap.geometria';
import type { Coluna } from './Bookmap.tipos';

const PASSO_IN = 0.8;
const PASSO_OUT = 1.25;

const MIN_COLS = 10;

export interface EstadoZoom {

  zoom: number | null;
  pan: number;
}

export interface ResultadoZoom extends EstadoZoom {

  igual: boolean;
}

export function aplicarZoom(
  cols: Coluna[],
  janelaMin: number,
  atual: EstadoZoom,
  deltaY: number,
  frac: number,
  larguraPlot: number,
): ResultadoZoom {
  const total = cols.length;
  if (!total) return { ...atual, igual: true };

  const base = Math.max(0, total - colunasDaJanela(cols, janelaMin));
  const jan = janela(total, colunasDaJanela(cols, janelaMin), atual.zoom, atual.pan);
  const visAtual = jan.i1 - jan.i0;
  const visTotal = Math.min(visAtual, total - base);

  const colSobCursor = Math.max(0, visTotal - atual.pan) + frac * visTotal;

  const passo = deltaY < 0 ? PASSO_IN : PASSO_OUT;
  const novo = Math.max(MIN_COLS, Math.min(total - base, Math.round(visTotal * passo)));
  if (novo === visAtual) return { ...atual, igual: true };

  const zoom = novo >= total - base ? null : novo;
  const vis = Math.min(total - base, zoom || total - base);
  const pan = Math.max(0, Math.min(
    total - base - vis,
    Math.round((total - base - vis) - (colSobCursor - frac * vis)),
  ));

  void larguraPlot;

  return { zoom, pan, igual: false };
}

export function fracDoCursor(el: HTMLCanvasElement, clientX: number): number {
  const { gwT } = geometria(el.clientWidth, el.clientHeight);
  const r = el.getBoundingClientRect();
  const x = clientX - r.left - mL;
  return Math.max(0, Math.min(1, x / gwT));
}
