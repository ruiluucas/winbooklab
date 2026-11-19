// Politica de backoff (2 s -> 30 s). O ciclo do ClienteWS tem teste proprio
// em cliente-ws.test.ts.
import { describe, expect, test } from 'vitest'
import { PoliticaReconexao } from '../reconexao'

describe('PoliticaReconexao', () => {
  test('2 s no inicio, dobra, para em 30 s', () => {
    const p = new PoliticaReconexao()
    expect([p.proxima(), p.proxima(), p.proxima()]).toEqual([2000, 4000, 8000])
    for (let i = 0; i < 10; i++) p.proxima()
    expect(p.proxima()).toBe(30000)
    expect(p.tentativas).toBe(14)
    p.reset()
    expect(p.tentativas).toBe(0)
    expect(p.proxima()).toBe(2000)
  })

  test('parametros customizados respeitam o teto', () => {
    const p = new PoliticaReconexao({ base: 100, max: 500, fator: 3 })
    expect([p.proxima(), p.proxima(), p.proxima()]).toEqual([100, 300, 500])
  })
})
