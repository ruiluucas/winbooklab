// Imutabilidade e acoes do estado: `aplicar()` nunca muta o recebido.
// A paridade com renderer/estado.js tem teste proprio em estado.test.ts.
import { describe, expect, test } from 'vitest'
import {
  aplicar, colunasDaJanela, estadoInicial, limparDados, redimensionarBuffer, trocarTimeframe,
  type EstadoLocal,
} from '../estado'

const frame = (dados: Record<string, unknown>): string => JSON.stringify({ tipo: 'estado', dados })

function alimentar(mensagens: Record<string, unknown>[], base: EstadoLocal = estadoInicial()): EstadoLocal {
  return mensagens.reduce((st, dados) => aplicar(st, frame(dados)).estado, base)
}

describe('estado (puro: nada e mutado no lugar)', () => {
  test('aplicar nao altera o estado recebido', () => {
    const antes = estadoInicial()
    const depois = aplicar(antes, frame({ ts: 1, mid: 100 })).estado
    expect(antes.recebidas).toBe(0)
    expect(antes.atual).toBeNull()
    expect(antes.raw).toEqual([])
    expect(antes.candles.tamanho).toBe(0)
    expect(depois).not.toBe(antes)
    expect(depois.candles).not.toBe(antes.candles)
  })

  test('estadoInicial() nao compartilha agregador nem ring entre instancias', () => {
    const a = estadoInicial()
    const b = estadoInicial()
    expect(a.candles).not.toBe(b.candles)
    expect(a.buffer).not.toBe(b.buffer)
  })

  test('trocarTimeframe reconstroi do raw e marca o chart', () => {
    const s = alimentar([{ ts: 100, mid: 10 }, { ts: 110, mid: 12 }, { ts: 130, mid: 14 }])
    const t = trocarTimeframe(s, 300)
    expect(t.candles.bucketSeg).toBe(300)
    expect(t.candles.tamanho).toBe(1)
    // `volume`/`nTicks` desde 04/12 (P0): sem agressão no frame, `null`.
    expect(t.candles.ultimo).toEqual({ time: 0, open: 10, high: 14, low: 10, close: 14, midOpen: 10, midHigh: 14, midLow: 10, midClose: 14,
                                       volume: null, nTicks: 0 })
    expect(t.sujo.chart).toBe(true)
    expect(s.candles.bucketSeg).toBe(60) // o antigo continua intacto
  })

  test('redimensionarBuffer reintegra as colunas que cabem', () => {
    const s = alimentar([1, 2, 3, 4, 5].map((ts) => ({ ts, mid: ts, ladder: [[2, ts, 1]] })))
    const r = redimensionarBuffer(s, 3)
    expect(r.buffer.capacidade).toBe(3)
    expect([0, 1, 2].map((i) => r.buffer.em(i)?.ts)).toEqual([3, 4, 5])
    expect(r.buffer.em(0)?.celulas).toEqual([[2, 3, 1]])
    expect(redimensionarBuffer(r, 3)).toBe(r) // mesmo tamanho: nada a fazer
  })

  test('colunasDaJanela sai da cadencia observada e limita ao tamanho', () => {
    const s = alimentar([1, 2, 3].map((ts) => ({ ts, mid: 1, ladder: [] })))
    expect(colunasDaJanela(s, 10)).toBe(3)
    expect(colunasDaJanela(estadoInicial(), 5)).toBe(0)
    const grosso = alimentar([0, 60, 120, 180].map((ts) => ({ ts, mid: 1, ladder: [] })))
    expect(colunasDaJanela(grosso, 1)).toBe(2) // 60 s de span, 1 ponto/20 s
  })

  test('limparDados zera dado e suja tudo, mas mantem conexao e contador', () => {
    const s = alimentar([{ ts: 1, mid: 100, ladder: [[2, 99, 1]], trades: [{ entrada: 1 }] }])
    const l = limparDados(s)
    expect(l.raw).toEqual([])
    expect(l.atual).toBeNull()
    expect(l.trades).toEqual([])
    expect(l.buffer.tamanho).toBe(0)
    expect(l.candles.tamanho).toBe(0)
    expect(l.sujo).toEqual({ bm: true, book: true, chart: true, painel: true, status: true })
    expect(l.recebidas).toBe(1)
    expect(l.conexao).toBe('desconectado')
    expect(s.buffer.tamanho).toBe(1) // o estado recebido nao foi tocado
  })
})
