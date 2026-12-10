

import { describe, expect, it } from 'vitest'

import { temVolumeDesenhavel } from './PainelPreco.partes'

const c = (volume: number | null) => ({ volume })

describe('temVolumeDesenhavel', () => {
  it('um candle ao vivo com volume já basta', () => {
    expect(temVolumeDesenhavel([c(null), c(null), c(27)])).toBe(true)
  })

  it('tudo null: sem volume (legenda avisa)', () => {
    expect(temVolumeDesenhavel([c(null), c(null)])).toBe(false)
  })

  it('série vazia: sem volume', () => {
    expect(temVolumeDesenhavel([])).toBe(false)
  })

  it('volume ZERO é volume conhecido, conta como presente', () => {

    expect(temVolumeDesenhavel([c(0)])).toBe(true)
  })

  it('não confunde null com 0 (a distinção existe e é o ponto)', () => {
    expect(temVolumeDesenhavel([c(null)])).toBe(false)
    expect(temVolumeDesenhavel([c(0)])).toBe(true)
  })
})
