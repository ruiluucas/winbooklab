

import type { LadoMT5 } from '../nucleo/tipos';

export interface Coluna {
  ts: number;
  mid: number | null;
  celulas: [LadoMT5, number, number][];
  compra: number;
  venda: number;
}

export interface Hit {
  idx: number;
  preco: number;
  precoAprox: number | null;
  volume: number | null;
  ladoVol: string | null;
  compra: number;
  venda: number;
  t: number;
  noVolume: boolean;
  x: number;
  y: number;
}

export interface Status {
  colunas: number;
  faixa: string;
}
