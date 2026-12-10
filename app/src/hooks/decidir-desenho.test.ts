

import { describe, expect, it } from 'vitest'

import { decidirDesenho } from './useChart.partes'

const candle = (time: number, close = 100) => ({
  time, open: 100, high: 101, low: 99, close,
  midOpen: 100, midHigh: 101, midLow: 99, midClose: close,
  volume: 10, nTicks: 1,
})

describe('decidirDesenho', () => {
  it('primeira vez: setData (não há nada no gráfico)', () => {
    const d = decidirDesenho([candle(60), candle(120)], null)
    expect(d.modo).toBe('completo')
  })

  it('só o último candle mudou: update', () => {
    const d = decidirDesenho([candle(60), candle(120, 105)], [60, 120])
    expect(d.modo).toBe('atualiza')
  })

  it('candle novo empurrando a janela: update, NÃO setData', () => {

    const d = decidirDesenho(
      [candle(60), candle(120), candle(180)],
      [60, 120],
    )
    expect(d.modo).toBe('atualiza')
  })

  it('janela DESLOCADA (primeiro mudou): completo', () => {

    const d = decidirDesenho([candle(120), candle(180)], [60, 120])
    expect(d.modo).toBe('completo')
  })

  it('lista vazia: nada a fazer', () => {
    expect(decidirDesenho([], [60, 60]).modo).toBe('nada')
    expect(decidirDesenho([], null).modo).toBe('nada')
  })

  it('sem referência anterior mas com dados: completo', () => {
    expect(decidirDesenho([candle(60)], null).modo).toBe('completo')
  })

  it('o modo "atualiza" devolve SÓ o último candle (custo O(1))', () => {
    const lista = Array.from({ length: 6000 }, (_, i) => candle(60 * i))
    const d = decidirDesenho(lista, [0, 60 * 5998])
    expect(d.modo).toBe('atualiza')
    expect(d.ultimo!.time).toBe(60 * 5999)
  })
})
