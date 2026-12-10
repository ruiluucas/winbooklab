

import { describe, expect, it } from 'vitest'

import { volume, corVol } from '../hooks/useChart.partes'
import { AgregadorCandles, type Candle } from './candles'

describe('volume do gráfico — semântica', () => {
  it('NÃO deriva volume de high/low', () => {

    const a: Candle = { time: 0, open: 100, high: 105, low: 100, close: 104,
                       midOpen: 100, midHigh: 105, midLow: 100, midClose: 104, volume: 7, nTicks: 0 }
    const b: Candle = { time: 60, open: 100, high: 105, low: 100, close: 104,
                       midOpen: 100, midHigh: 105, midLow: 100, midClose: 104, volume: 900, nTicks: 0 }

    const va = volume(a)
    expect(va, 'amplitude disfarçada de volume de novo').not.toBe(volume(b))
  })

  it('devolve o volume REAL do candle', () => {
    const c: Candle = { time: 0, open: 100, high: 110, low: 90, close: 105,
                       midOpen: 100, midHigh: 110, midLow: 90, midClose: 105, volume: 42, nTicks: 0 }
    expect(volume(c)).toBe(42)
  })

  it('candle sem volume conhecido devolve null, não 1', () => {
    const c: Candle = { time: 0, open: 100, high: 110, low: 90, close: 105,
                       midOpen: 100, midHigh: 110, midLow: 90, midClose: 105, volume: null, nTicks: 0 }
    expect(volume(c)).toBeNull()
  })

  it('amplitude grande e volume 0 não vira barra', () => {

    const c: Candle = { time: 0, open: 100, high: 200, low: 100, close: 200,
                       midOpen: 100, midHigh: 200, midLow: 100, midClose: 200, volume: 0, nTicks: 0 }
    expect(volume(c)).toBe(0)
  })

  it('cor da barra segue o candle, mesmo sem volume', () => {
    const alta: Candle = { time: 0, open: 100, high: 110, low: 100, close: 108,
                       midOpen: 100, midHigh: 110, midLow: 100, midClose: 108, volume: null, nTicks: 0 }
    const baixa: Candle = { time: 0, open: 108, high: 110, low: 100, close: 100,
                       midOpen: 108, midHigh: 110, midLow: 100, midClose: 100, volume: null, nTicks: 0 }
    expect(corVol(alta)).not.toBe(corVol(baixa))
  })
})

describe('AgregadorCandles — acumula volume real', () => {
  it('soma o volume agressivo no balde do candle', () => {
    const ag = new AgregadorCandles(60, 100)
    ag.push(1000, 170_000, 5)
    ag.push(1010, 170_010, 3)
    ag.push(1070, 170_020, 9)

    const [c1, c2] = ag.lista
    expect(c1.volume).toBe(8)
    expect(c2.volume).toBe(9)
  })

  it('candle sem evento de agressão tem volume null, não zero', () => {

    const ag = new AgregadorCandles(60, 100)
    ag.push(1000, 170_000, null)

    expect(ag.lista[0].volume).toBeNull()
  })

  it('volume null vira número quando o dado chega no mesmo balde', () => {
    const ag = new AgregadorCandles(60, 100)
    ag.push(1000, 170_000, null)
    ag.push(1010, 170_010, 4)

    expect(ag.lista[0].volume).toBe(4)
  })

  it('nTicks conta os eventos recebidos, separado do volume', () => {
    const ag = new AgregadorCandles(60, 100)
    ag.push(1000, 170_000, 5)
    ag.push(1010, 170_010, 0)

    expect(ag.lista[0].nTicks).toBe(2)
    expect(ag.lista[0].volume).toBe(5)
  })
})
