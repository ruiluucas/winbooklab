// estado-tipos.ts — o formato do estado local e o que ele marca como sujo.
//
// POR QUE AQUI E NAO EM estado.ts
//   O tipo e a fabrica do estado inicial sao lidos por todo mundo (store, hooks,
//   testes), enquanto `aplicar` e quem muta. Separar deixa cada arquivo pequeno
//   e o import do tipo nao arrasta a logica de contagem de coluna.
import type { EstadoWS, Posicao, Stats, Trade, Zona } from './tipos'
import { AgregadorCandles } from './candles'
import { BufferColunas } from './buffer'
import type { MemoriaOperacao, Operacao } from './operacao'

// O que precisa ser REPINTADO depois de um push. Cada painel tem sua cadencia
// (bookmap 300 ms, book 200 ms, grafico 500 ms, status 1 s): a flag diz "ha
// novidade", o rAF de cada painel decide quando desenhar.
export interface Sujo {
  bm: boolean
  book: boolean
  chart: boolean
  painel: boolean
  status: boolean
}

export const SUJO_TUDO = (): Sujo => ({ bm: true, book: true, chart: true, painel: true, status: true })

export interface EstadoLocal {
  // ---- conexao ----
  conexao: 'conectando' | 'conectado' | 'desconectado'
  url: string
  recebidas: number
  enviadas: number
  ultimaMensagem: number // Date.now() da ultima msg valida
  quedas: number

  // ---- dado ----
  buffer: BufferColunas
  candles: AgregadorCandles
  atual: EstadoWS | null
  raw: [number, number][] // [ts, mid] na ordem em que chegaram (para trocar timeframe)
  posicao: Posicao | null
  trades: Trade[]
  stats: Stats | null
  zonas: Zona[]
  pernadas: number
  alvo: number | null
  stop: number | null
  sigma: number | null
  sessao: 'ligada' | 'parada' | 'desconhecida'
  modo: string
  operacao: Operacao | null

  // ---- pintura ----
  sujo: Sujo
  ultimoDesenho: { bm: number; paineis: number; chart: number }
  memoriaOperacao: MemoriaOperacao | null
}

export interface ResultadoAplicar {
  estado: EstadoLocal
  sujo: Sujo
  descartado: boolean
}

export function estadoInicial(): EstadoLocal {
  return {
    conexao: 'desconectado',
    url: 'ws://127.0.0.1:8765',
    recebidas: 0,
    enviadas: 0,
    ultimaMensagem: 0,
    quedas: 0,
    buffer: new BufferColunas(2000),
    // Cada instancia tem seu proprio agregador: trocar bucket no objeto
    // compartilhado afetaria a serie que esta na tela no meio de um update.
    candles: new AgregadorCandles(60, 6000),
    atual: null,
    raw: [],
    posicao: null,
    trades: [],
    stats: null,
    zonas: [],
    pernadas: 0,
    alvo: null,
    stop: null,
    sigma: null,
    sessao: 'desconhecida',
    modo: 'paper',
    operacao: null,
    sujo: SUJO_TUDO(),
    ultimoDesenho: { bm: 0, paineis: 0, chart: 0 },
    memoriaOperacao: null,
  }
}
