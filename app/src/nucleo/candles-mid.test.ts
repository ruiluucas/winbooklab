

import { describe, expect, it } from 'vitest'
import { AgregadorCandles } from './candles'
import type { Candle } from './candles'

const midBate = (c: Candle) =>
  c.midOpen === c.open && c.midHigh === c.high &&
  c.midLow === c.low && c.midClose === c.close

describe('Candle.mid* — mesmo valor, nome honesto', () => {
  it('candle recém-criado nasce com os quatro mid* iguais ao preço', () => {
    const a = new AgregadorCandles(60)
    const r = a.push(100, 170_500)
    expect(r).not.toBeNull()
    const c = a.lista[0]
    expect(c).toMatchObject({
      midOpen: 170_500, midHigh: 170_500, midLow: 170_500, midClose: 170_500,
    })
    expect(midBate(c)).toBe(true)
  })

  it('mid* reage a preço UM ponto acima do high (mordida contra off-by-one)', () => {

    const a = new AgregadorCandles(60)
    a.push(60, 100)
    a.push(61, 101)
    a.push(62, 140)
    a.push(63, 141)
    a.push(64, 140)
    const c = a.lista[0]
    expect(c.high).toBe(141)
    expect(c.midHigh).toBe(141)
    expect(midBate(c)).toBe(true)
  })

  it('mid* acompanha a MESMA mutação de high/low/close', () => {

    const a = new AgregadorCandles(60)
    a.push(60, 100)
    a.push(70, 140)
    a.push(80, 60)
    a.push(90, 95)
    expect(a.tamanho).toBe(1)
    const c = a.lista[0]
    expect(c).toMatchObject({ open: 100, high: 140, low: 60, close: 95 })
    expect(c).toMatchObject({ midOpen: 100, midHigh: 140, midLow: 60, midClose: 95 })
    expect(midBate(c)).toBe(true)
  })

  it('mid* NÃO recebe volume nem nTicks (são preço, não tamanho)', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 100, 7)
    a.push(110, 120, 900)
    const c = a.lista[0]
    expect(c.volume).toBe(907)
    expect(c.nTicks).toBe(2)

    for (const k of ['midOpen', 'midHigh', 'midLow', 'midClose'] as const) {
      expect(c[k]).not.toBe(907)
      expect(c[k]).toBeGreaterThanOrEqual(60)
      expect(c[k]).toBeLessThanOrEqual(140)
    }
  })

  it('todo candle produzido por reconstruir() mantém mid * igual ao legado', () => {
    const a = new AgregadorCandles(60)
    a.reconstruir([[100, 10], [110, 14], [119, 9], [125, 12], [180, 30], [190, 21]])
    expect(a.tamanho).toBe(3)
    for (const c of a.lista) expect(midBate(c)).toBe(true)

    expect(a.lista[0]).toMatchObject({ open: 10, high: 14, low: 9, close: 9 })
    expect(a.lista[0]).toMatchObject({ midOpen: 10, midHigh: 14, midLow: 9, midClose: 9 })
  })

  it('volume null não torna os mid* null (preço existe sem negócio)', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 170_000, null)
    const c = a.lista[0]
    expect(c.volume).toBeNull()
    expect(c.midOpen).toBe(170_000)
    expect(midBate(c)).toBe(true)
  })

  it('clone() preserva os mid* da cópia', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 10); a.push(110, 15)
    const b = a.clone()
    expect(midBate(b.lista[0])).toBe(true)
    expect(b.lista[0].midHigh).toBe(15)
  })
})
