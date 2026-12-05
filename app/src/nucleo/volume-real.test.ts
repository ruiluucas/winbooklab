// O volume do gráfico era AMPLITUDE de preço disfarçada de volume.
//
// O DEFEITO (auditoria 04/12/2026 — P0)
//
//     export const volume = (c: Candle): number =>
//       Math.max(1, Math.round(Math.abs(c.high - c.low) * 10 + 1));
//
//   A série é `HistogramSeries` com `priceFormat: { type: 'volume' }`, e os
//   candles são construídos com o `mid` — não com negócio executado. Um candle
//   de 5 pts de amplitude mostrava "volume 51"; um de 50 pts, "501". Não há
//   relação com contratos negociados.
//
//   O `.max(1, ...)` garante que a barra NUNCA fica zerada: um candle sem
//   nenhum negócio mostrava volume 1. A ausência de dado ficava invisível —
//   que é o pior modo de falha numa tela de tape reading.
//
// O QUE ESTES TESTES TRAVAM
//   1. `volume()` do gráfico NÃO pode ser calculado a partir de high/low.
//   2. Candle sem volume conhecido devolve `null`, nunca um número inventado.
//   3. Volume real vem do contrato (`volPorSegundo`), agregado por balde.
//   4. O `Candle` carrega o volume; sem ele não há como mostrar nada honesto.

import { describe, expect, it } from 'vitest'

import { volume, corVol } from '../hooks/useChart.partes'
import { AgregadorCandles, type Candle } from './candles'

describe('volume do gráfico — semântica', () => {
  it('NÃO deriva volume de high/low', () => {
    // Dois candles de amplitude idêntica e volume diferente: se a função
    // devolver o mesmo número, está medindo amplitude.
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
    // O caso que o `.max(1,...)` escondia: candle amplo, ZERO negócio.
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
    expect(c1.volume).toBe(8)      // 5 + 3, ambos no balde de 1000
    expect(c2.volume).toBe(9)      // balde novo
  })

  it('candle sem evento de agressão tem volume null, não zero', () => {
    // `null` = não sei. Zero seria a afirmação "nenhum contrato negociado",
    // que é diferente de "não recebi o dado".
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
    ag.push(1010, 170_010, 0)     // evento sim, negócio zero

    expect(ag.lista[0].nTicks).toBe(2)
    expect(ag.lista[0].volume).toBe(5)
  })
})
