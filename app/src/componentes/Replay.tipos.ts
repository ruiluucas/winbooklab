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

/**
 * Perfil DESENVOLVIDO: um ponto a cada ~30 s, recalculado só com o volume
 * acumulado ATÉ aquele instante. O POC se move conforme o dia se forma —
 * diferente do `refDia`, que é fixo e vem do pregão anterior.
 *
 * Nunca contém informação futura: no instante T, só entram negócios ≤ T.
 */
export interface PontoPerfil {
  ts: number;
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

  // ── auditoria da reancoragem ──
  // O `a9h2.json` original foi gerado com um mid que misturava snapshots do
  // mesmo segundo. O exportador reancora entrada/saída no mid REAL da coluna
  // exportada. `preco_orig` guarda o valor antigo para comparação.
  /** false = não havia book no instante; o preço é o do a9h2 e NÃO foi medido. */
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
  /** Perfil desenvolvido do próprio dia (~30 s por ponto). Pode faltar em JSON antigo. */
  perfilDev?: PontoPerfil[];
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
