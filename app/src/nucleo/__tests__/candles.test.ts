// Porte 1:1 dos casos de candles de tests/nucleo.test.js + tipos.
import { describe, expect, test } from 'vitest'
import { AgregadorCandles } from '../candles'

describe('candles (paridade)', () => {
  test('agrega por balde e fecha o candle certo', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 10); a.push(110, 12); a.push(119, 9) // balde 60..119
    a.push(120, 15) // novo balde 120..179
    expect(a.tamanho).toBe(2)
    // `volume`/`nTicks` desde 04/12 (P0): sem evento de agressão passa `null`,
    // e `null` significa "não sei" — o candle não inventa volume.
    // mid* desde 05/12: MESMOS valores do OHLC legado (que sempre foi mid).
    expect(a.lista[0]).toEqual({ time: 60, open: 10, high: 12, low: 9, close: 9,
                                midOpen: 10, midHigh: 12, midLow: 9, midClose: 9,
                                volume: null, nTicks: 0 })
    expect(a.ultimo?.time).toBe(120)
    expect(a.ultimo?.open).toBe(15)
  })

  test('fora de ordem nao reescreve candle fechado', () => {
    const a = new AgregadorCandles(60)
    a.push(120, 15)
    expect(a.push(100, 99)).toBeNull()
    expect(a.lista[0].low).toBe(15)
  })

  test('troca de bucket reconstroi a partir do historico cru', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 10); a.push(110, 12); a.push(130, 14)
    const brutos: [number, number][] = [[100, 10], [110, 12], [130, 14]]
    // trocar o balde = criar agregador novo e reconstruir do raw (Estado faz isso)
    const b = new AgregadorCandles(300)
    b.reconstruir(brutos)
    expect(b.tamanho).toBe(1)
    expect(b.ultimo!.time).toBe(0)
    expect([b.ultimo!.open, b.ultimo!.high, b.ultimo!.low, b.ultimo!.close]).toEqual([10, 14, 10, 14])
  })

  test('respeita o teto de memoria', () => {
    const a = new AgregadorCandles(1, 5)
    for (let t = 0; t < 20; t++) a.push(t, t)
    expect(a.tamanho).toBe(5)
    expect(a.primeiro?.time).toBe(15)
  })
})

describe('candles (invariantes)', () => {
  test('time sai em SEGUNDOS, nao milissegundos', () => {
    const a = new AgregadorCandles(60)
    a.push(1763481600.5, 132480)
    expect(a.ultimo?.time).toBe(Math.floor(1763481600.5 / 60) * 60)
  })

  test('preco ou ts nao finito nao cria candle', () => {
    const a = new AgregadorCandles(60)
    expect(a.push(Number.NaN, 10)).toBeNull()
    expect(a.push(100, Number.NaN)).toBeNull()
    expect(a.push(100, Number.POSITIVE_INFINITY)).toBeNull()
    expect(a.tamanho).toBe(0)
  })

  test('bucket e teto minimos sao 1 e 2', () => {
    const a = new AgregadorCandles(0, 1)
    expect(a.bucketSeg).toBe(1)
    expect(a.max).toBe(2)
  })

  test('push devolve novo=true so quando abre balde', () => {
    const a = new AgregadorCandles(60)
    expect(a.push(100, 10)?.novo).toBe(true)
    const r = a.push(101, 11)
    expect(r?.novo).toBe(false)
    expect(r?.candle).toBe(a.lista[0])
  })

  test('reconstruir sem lista zera e limpar zera', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 10)
    expect(a.reconstruir(null)).toEqual([])
    a.push(100, 10)
    a.limpar()
    expect(a.tamanho).toBe(0)
    expect(a.primeiro).toBeNull()
    expect(a.ultimo).toBeNull()
  })
})
