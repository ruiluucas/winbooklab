

export const LADO_ASK = 1 as const;
export const LADO_BID = 2 as const;

export type LadoMT5 = typeof LADO_ASK | typeof LADO_BID;
export type Celula = [lado: LadoMT5, preco: number, volume: number];
export type Ladder = Celula[];

export type Zona = [lo: number, hi: number];

export interface Trade {
  entrada: number | null;
  saida: number | null;
  pnl: number | null;
  motivo: string;
  dur: number | null;
}

export interface Stats {
  n: number;
  total: number;
  mediana: number;
  acerto: number;
}

export interface Posicao {
  entrada: number;
  direcao: number;
  alvoPreco: number | null;
  stopPreco: number | null;
}

export interface VolAgressivo {
  compra: number;
  venda: number;
}

export interface Microestrutura {
  poc: number | null;
  vah: number | null;
  val: number | null;
  delta_total: number;
  poc_d1: number | null;
  vah_d1: number | null;
  val_d1: number | null;

  poc_d1_virgem: boolean;
  microprice: number | null;

  book_skew: number | null;
  ofi_1s: number;
  ofi_5s: number;

  ofi_norm_1s?: number;

  taxa_recomposicao_l1?: number;
  absorcao: 'compra' | 'venda' | null;
  exaustao: 'alta' | 'baixa' | null;
  dist_zona: number | null;
}

export interface EstadoWS {
  ts: number;
  mid: number | null;
  ladder: Ladder;
  zonas: Zona[];
  pernadas: number;
  alvo: number | null;
  stop: number | null;
  posicao: Posicao | null;
  trades: Trade[];
  stats: Stats;
  sigma: number | null;
  ativo: boolean;
  modo: string;
  ponte: boolean;
  ponteErro: string | null;

  semDadoS?: number | null;

  volAgressivo: VolAgressivo | null;

  volPorSegundo?: Array<[number, number, number]> | null;

  microestrutura?: Microestrutura | null;

  coleta?: Coleta | null;

  arquivo?: Arquivo | null;
}

export interface Coleta {

  n_snap: number;

  n_tick: number;

  n_reconexao: number;

  lat_med: number;

  lat_p95: number;

  uptime: number;

  tick_ok?: boolean;
  book_ok?: boolean;

  idade_tick_s?: number | null;
  idade_book_s?: number | null;

  erros?: string[];
}

export interface Arquivo {
  buffer: number;
  decisoes: number;
  descartados: number;
  gravados: Record<string, number>;
  erro: string | null;
  conectado: boolean;
}

export interface EnvelopeWS {
  tipo: 'estado'
  dados: EstadoWS

  bruto?: Record<string, unknown>
}

export type Bruto = Record<string, unknown> | null | undefined;
export type NumeroBruto = number | string | null | undefined;
