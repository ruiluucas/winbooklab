// tipos.ts — o contrato do WebSocket como tipo (ver docs/CONTRATO-UI.md §1).
//
// POR QUE ISTO EXISTE
//   O renderer nao pode confiar no formato do servidor: campo faltando, null no
//   lugar do objeto, numero como string (JSON do Python serializa Decimal assim)
//   sao todos plausiveis. Por isso o PRIMEIRO tipo aqui e o `Bruto` — o que chega
//   de fora, com tudo opcional e possivelmente errado. Os tipos internos
//   (`EstadoWS` e cia) so existem DEPOIS de `contrato.ts` normalizar; escrever o
//   app contra eles evita que um campo faltante vire bug de tela.
//
// QUAL LADO E QUAL
//   MT5 numera 1 = ASK (venda) e 2 = BID (compra). Inverter troca compra por
//   venda no bookmap inteiro — a constante esta aqui para ninguem "arrumar".

export const LADO_ASK = 1 as const;
export const LADO_BID = 2 as const;

// [lado, preco, volume] — 1 = ask, 2 = bid.
export type LadoMT5 = typeof LADO_ASK | typeof LADO_BID;
export type Celula = [lado: LadoMT5, preco: number, volume: number];
export type Ladder = Celula[];

// [lo, hi] — semantica de FAIXA (lo <= hi). Nao e [preco, preco].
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

// `ponte` e boolean depois do contrato (o servidor antigo mandava texto); false
// = nao esta lendo o MT5. `ativo` = a regra esta autorizada a decidir. O botao
// so fica "ligado" quando os dois concordam (AGENTS.md §3).
/** Motor de microestrutura (Fase 3, 21/11/2026).
 *
 *  Volume Profile da sessão (POC/VAH/VAL), referência de D-1, microprice,
 *  desequilíbrio do livro, OFI curto e detectores de absorção/exaustão.
 *  `null` quando o core não tiver o motor — nunca se inventa valor. */
export interface Microestrutura {
  poc: number | null;
  vah: number | null;
  val: number | null;
  delta_total: number;
  poc_d1: number | null;
  vah_d1: number | null;
  val_d1: number | null;
  /** true = o preço AINDA NÃO tocou o POC de ontem neste pregão. */
  poc_d1_virgem: boolean;
  microprice: number | null;
  /** [-1, +1]: +1 só bid no livro, -1 só ask. */
  book_skew: number | null;
  ofi_1s: number;
  ofi_5s: number;
  /** OFI de 1 s normalizado pela profundidade média do topo.
   *  Fração do livro consumida por segundo; 0 quando não há profundidade. */
  ofi_norm_1s?: number;
  /** Volume reposto no melhor bid/ask SEM o preço andar, na janela de 1 s.
   *  Separa absorção real (recarga de lote) de simples consumo de fila. */
  taxa_recomposicao_l1?: number;
  absorcao: 'compra' | 'venda' | null;
  exaustao: 'alta' | 'baixa' | null;
  dist_zona: number | null;
}

export interface EstadoWS {
  ts: number; // segundos (hora do servidor MT5, GMT-3)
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
  modo: string; // 'paper' | 'real' — normalizado em minusculo
  ponte: boolean;
  ponteErro: string | null;
  /** Segundos desde o último snapshot do book; null se o book nunca chegou.
   *  A faixa usa isto para dizer "sem dado há X" com a ponte LIGADA — o caso
   *  de mercado fechado, em que tudo parecia verde e o preço estava velho. */
  semDadoS?: number | null;
  /** Volume agressivo. `volAgressivo` é janela móvel de 30 s (painel);
   *  `volPorSegundo` é DISCRETO por segundo — é o que o bookmap desenha. */
  volAgressivo: VolAgressivo | null;
  /** `[[epoch_s, compra, venda], ...]` do mais antigo ao mais recente.
   *  Ausente em core antigo — o bookmap então cai na janela móvel e mostra
   *  a rampa, mas não quebra. */
  volPorSegundo?: Array<[number, number, number]> | null;
  /** Volume Profile + microestrutura. `null` se o core não mandou. */
  microestrutura?: Microestrutura | null;
  /** Saúde da CAPTURA — quantos dados chegaram e quantos foram gravados.
   *  `null`/ausente quando o core não mandou (versão antiga). */
  coleta?: Coleta | null;
  /** Estado do gravador (buffer, gravados, erro). */
  arquivo?: Arquivo | null;
}

/**
 * Contadores de captura que o core publica a cada frame.
 *
 * Por que isto existe: sem esses números não há como responder "estou
 * capturando?" no app. Em 23/11 o tick ficou 3 dias parado e a tela não
 * dizia nada — o preço do book continuava andando e parecia saudável.
 */
export interface Coleta {
  /** Snapshots de book recebidos desde o boot. */
  n_snap: number;
  /** Negócios recebidos desde o boot. Zero com book subindo = tick morto. */
  n_tick: number;
  /** Quantas vezes o colega reconectou — sinal de ponte instável. */
  n_reconexao: number;
  /** Latência mediana de chegada, em ms. */
  lat_med: number;
  /** Latência no percentil 95, em ms. */
  lat_p95: number;
  /** Segundos desde o boot do core. */
  uptime: number;
  /** ALGUM dado nos últimos segundos. `n_tick` é acumulador e congela em
   *  silêncio quando o fluxo morre — estes booleanos não. */
  tick_ok?: boolean;
  book_ok?: boolean;
  /** Idade do último dado de cada fluxo, em segundos. */
  idade_tick_s?: number | null;
  idade_book_s?: number | null;
  /** Últimos erros registrados pelo coletor (máx. 5). */
  erros?: string[];
}

/** Estado do gravador. `erro` preenchido é o caso que trava tudo em silêncio. */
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
  // Payload normalizado. `modo` e `trades` (e o resto do que volta com padrao)
  // ganham valor mesmo quando o servidor NAO mandou o campo — por isso o
  // envelope carrega o bruto junto: `'modo' in envelope.bruto` diz se o campo
  // veio de verdade ou se e padrao do normalizador.
  bruto?: Record<string, unknown>
}

// O que chega de fora, ainda nao confiavel. `numero` aceita string/Decimal.
export type Bruto = Record<string, unknown> | null | undefined;
export type NumeroBruto = number | string | null | undefined;
