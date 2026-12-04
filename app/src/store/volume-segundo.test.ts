// Volume por segundo atrasado não pode virar zero — tem de ser "não sei".
//
// O DEFEITO (05/12/2026, apontado pelo usuário: "fica mostrando vol: indisponível")
//
//   O core manda `volPorSegundo` com 298 buckets — o dado EXISTE. Mas o `ts`
//   do frame é ~3 s mais novo que o último bucket da lista (medido:
//   frame 1796387280, último bucket 1796387277).
//
//   `volumeDoSegundo` procurava o bucket de `Math.floor(e.ts)` e, não achando,
//   caía no `return 0` com o comentário "ninguém agrediu AINDA". O caso real
//   era outro: "esse segundo ainda não apareceu na lista". Zero afirma
//   "nenhum negócio"; o correto é `null` — "não sei".
//
//   Consequência visível: todo candle saía com volume 0, o histograma ficava
//   vazio e a legenda dizia "vol: indisponível". Exatamente o sintoma.
//
// O QUE ESTE TESTE TRAVA
//   1. Segundo ausente da janela -> `null`, nunca 0.
//   2. Segundo presente -> valor real (compra + venda).
//   3. Segundo ANTERIOR ao início da lista -> `null` também.
//   4. Lista vazia -> `null`.
//   5. Zero de verdade (bucket existe com 0+0) continua sendo 0.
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
    // O caso real: o frame vem ~3 s à frente do último bucket publicado.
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
    // Aqui SIM é "ninguém agrediu": o bucket existe e está vazio.
    expect(volumeDoSegundo(estado(1002.5, lista))).toBe(0)
  })

  it('não escolhe o bucket errado quando o ts está no meio', () => {
    const grande: Bucket[] = Array.from({ length: 300 }, (_, i) => [2000 + i, i, 1])
    expect(volumeDoSegundo(estado(2150.7, grande))).toBe(150 + 1)
  })
})
