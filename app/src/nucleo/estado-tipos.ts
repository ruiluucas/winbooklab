

import type { EstadoWS, Posicao, Stats, Trade, Zona } from './tipos'
import { AgregadorCandles } from './candles'
import { BufferColunas } from './buffer'
import type { MemoriaOperacao, Operacao } from './operacao'

export interface Sujo {
  bm: boolean
  book: boolean
  chart: boolean
  painel: boolean
  status: boolean
}

export const SUJO_TUDO = (): Sujo => ({ bm: true, book: true, chart: true, painel: true, status: true })

export interface EstadoLocal {

  conexao: 'conectando' | 'conectado' | 'desconectado'
  url: string
  recebidas: number
  enviadas: number
  ultimaMensagem: number
  quedas: number

  buffer: BufferColunas
  candles: AgregadorCandles
  atual: EstadoWS | null
  raw: [number, number][]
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
