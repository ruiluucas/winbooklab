// Bookmap.geometria — margens, retangulos e janela visivel.
//
// Margin left 8 / right 68 (eixo de preco) / top 8 / bottom 24 (eixo de tempo).
// 18% da altura do painel e o volume agressivo; ele fica embaixo, no mesmo eixo
// de colunas, separado do heatmap por 6 px.
import type { Coluna } from './Bookmap.tipos';

export const mL = 8;
export const mR = 68;
export const mT = 8;
export const mB = 24;
export const FRAC_VOL = 0.18;
export const TICK = 5; // WIN: o tick e 5 pontos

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

// Indices [i0, i1) visiveis. `total` = tamanho do ring; `nJanela` = colunas que
// a janela de tempo comporta; `zoomCols` null = enquadra a janela inteira;
// `panCol` = quantas colunas recuar a partir da BORDA DIREITA (fim do bloco).
//
// POR QUE `panCol` ESTAVA MORTO
//   A versão anterior fazia:
//       base = total - nJanela
//       i1   = base + visiveis
//       i0   = max(base, i1 - visiveis - panCol)
//   Como `i1 - visiveis === base`, a conta vira `max(base, base - panCol)`, que
//   é SEMPRE `base`: o `- panCol` era anulado pelo próprio limite inferior.
//   Resultado: arrastar não movia nada e `i0` saía igual para pan 0, 100 ou
//   1500 (verificado). O sintoma que o usuário relatou foi "não consigo mover
//   pro lado com zoom habilitado".
//
//   Agora o limite é `min(base, max(0, base - panCol))`: `panCol > 0` empurra
//   a janela para TRÁS (para o passado), `panCol = 0` deixa no fim. O teto é
//   `base` porque não faz sentido mostrar além do fim do bloco, e o piso é 0
//   porque não há coluna antes do começo.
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

// Quantas colunas a janela de `minutos` comporta, na cadencia observada.
// Sem query: sai da diferenca de ts entre a primeira e a ultima coluna.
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

// Faixa de preco da janela visivel (nao do historico inteiro): com zoom, a
// escala acompanha o que aparece. Ignora o mid, que pode esticar a escala.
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

// Faixa de preco alinhada ao tick, para hit-test/status (o desenho recalcula).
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

