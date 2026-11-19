// Bookmap.tipos — o que o bookmap precisa ver de um snapshot.
//
// `Coluna` e o formato do ring (`buffer.ts`) apos `estado.ts` montar a ladder:
// cada coluna = um snapshot do WS, sem agregar. O bookmap so le; nao constroi.
import type { LadoMT5 } from '../nucleo/tipos';

export interface Coluna {
  ts: number;
  mid: number | null;
  celulas: [LadoMT5, number, number][];
  compra: number;
  venda: number;
}

// Celula sob o cursor (crosshair/tooltip).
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
