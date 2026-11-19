// Bookmap.zoom — a matemática do zoom por scroll, pura e testável.
//
// Separada do hook porque é só aritmética: entra (total de colunas, janela,
// pânico atual, posição do cursor, passo) e sai (nova janela visível, novo pan).
// Testar isso com 10 números é mais barato e mais confiável que simular wheel.
import { colunasDaJanela, geometria, janela, mL } from './Bookmap.geometria';
import type { Coluna } from './Bookmap.tipos';

/** Fator por sentido do scroll. Zoom-out é mais agressivo que zoom-in. */
const PASSO_IN = 0.8;
const PASSO_OUT = 1.25;
/** Nunca menos que isso de colunas na tela (abaixo disso o heatmap vira ruído). */
const MIN_COLS = 10;

export interface EstadoZoom {
  /** quantas colunas na tela; null = seguir a janela padrão */
  zoom: number | null;
  pan: number;
}

export interface ResultadoZoom extends EstadoZoom {
  /** true quando nada mudou — o chamador evita redesenhar */
  igual: boolean;
}

/**
 * Aplica um passo de zoom ancorado no cursor.
 * `frac` é a posição horizontal do cursor dentro da área de plotagem, 0..1.
 */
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

  // Coluna sob o cursor: o zoom tem de manter ela no lugar, senão o heatmap
  // "foge" para o lado a cada scroll.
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

  // `larguraPlot` fica na assinatura para o chamador não precisar recalcular
  // geometria só para obter `gwT`; a conta não usa o valor absoluto.
  void larguraPlot;

  return { zoom, pan, igual: false };
}

/** Área de plotagem horizontal a partir do canvas, para o cursor virar `frac`. */
export function fracDoCursor(el: HTMLCanvasElement, clientX: number): number {
  const { gwT } = geometria(el.clientWidth, el.clientHeight);
  const r = el.getBoundingClientRect();
  const x = clientX - r.left - mL;
  return Math.max(0, Math.min(1, x / gwT));
}
