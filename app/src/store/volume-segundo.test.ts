

import { describe, expect, it } from 'vitest'

import { volumeDoSegundo } from '../store/analise'

type Bucket = [number, number, number]

const estado = (ts: number, buckets: Bucket[] | undefined) => ({
  ts,
  volPorSegundo: buckets,
}) as never

describe('volumeDoSegundo', () => {
  const lista: Bucket[] = [
    [1000, 5, 3],
    [1001, 10, 0],
    [1002, 0, 0],
  ]

  it('segundo presente devolve compra + venda', () => {
    expect(volumeDoSegundo(estado(1000.9, lista))).toBe(8)
    expect(volumeDoSegundo(estado(1001.2, lista))).toBe(10)
  })

  it('segundo MAIS NOVO que a lista devolve null, não 0', () => {

    expect(volumeDoSegundo(estado(1005.0, lista))).toBeNull()
    expect(volumeDoSegundo(estado(1003.0, lista))).toBeNull()
  })

  it('segundo ANTERIOR à janela devolve null', () => {
    expect(volumeDoSegundo(estado(999.0, lista))).toBeNull()
  })

  it('lista vazia ou ausente devolve null', () => {
    expect(volumeDoSegundo(estado(1000, []))).toBeNull()
    expect(volumeDoSegundo(estado(1000, undefined))).toBeNull()
  })

  it('zero real (bucket existente com 0+0) continua zero', () => {

    expect(volumeDoSegundo(estado(1002.5, lista))).toBe(0)
  })

  it('não escolhe o bucket errado quando o ts está no meio', () => {
    const grande: Bucket[] = Array.from({ length: 300 }, (_, i) => [2000 + i, i, 1])
    expect(volumeDoSegundo(estado(2150.7, grande))).toBe(150 + 1)
  })
})
