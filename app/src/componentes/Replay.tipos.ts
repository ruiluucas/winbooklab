

import type { Coluna } from '../componentes/Bookmap.tipos';

export type { Coluna };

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

export interface RefVolume {
  poc: number;
  hvn: number[];
  lvn: number[];
}

export interface PontoPerfil {
  ts: number;
  poc: number;
  hvn: number[];
  lvn: number[];
}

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

  reancorado?: boolean;
  preco_orig?: number;
  saida_orig?: number;
  motivo_nao_reancorado?: string;
}

export interface Indice {
  dia: string;
  symbol: string;
  gerado: string;
  refDia: RefVolume | null;

  perfilDev?: PontoPerfil[];
  blocos: Bloco[];
  trades: TradeA9[];
}

export interface Marca {
  tipo: 'entrada' | 'saida' | 'stop' | 'alvo';
  ts: number;
  preco: number;
  direcao: 1 | -1;
  trade: TradeA9;
}
