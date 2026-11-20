// Replay.tipos — contrato do JSON que o exportador Python escreve.
//
// A `Coluna` é a MESMA do bookmap ao vivo (`Bookmap.tipos.ts`): o componente
// não sabe se o dado veio do WebSocket ou de disco. Isso é deliberado — um
// formato só, dois produtores.

import type { Coluna } from '../componentes/Bookmap.tipos';

export type { Coluna };

/** Um bloco de ~30 min em disco. */
export interface Bloco {
  arquivo: string;
  inicio: string;
  fim: string;
  label: string;
  colunas: number;
  celulas: number;
  precoMin: number;
  precoMax: number;
  kb: number;
}

/** Referências de Volume Profile do dia ANTERIOR (congeladas). */
export interface RefVolume {
  poc: number;
  hvn: number[];
  lvn: number[];
}

/** Trade do A9, como o exportador grava. */
export interface TradeA9 {
  sessao_id: string;
  ordem_na_sessao: number;
  pontos_liquidos: number;
  risco_pts: number;
  entrada: number;
  saida: number;
  direcao: number;
  motivo: string;
  ts_entrada: string;
  ts_saida: string;
}

export interface Indice {
  dia: string;
  symbol: string;
  gerado: string;
  refDia: RefVolume | null;
  blocos: Bloco[];
  trades: TradeA9[];
}

/** Marcador desenhado sobre o bookmap. */
export interface Marca {
  tipo: 'entrada' | 'saida' | 'stop' | 'alvo';
  ts: number;
  preco: number;
  direcao: 1 | -1;
  trade: TradeA9;
}
