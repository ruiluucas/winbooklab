// Porte 1:1 dos casos de buffer de tests/nucleo.test.js + tipos.
import { describe, expect, test } from 'vitest'
import { BufferColunas, deEstado } from '../buffer'
import { estado } from '../contrato'

describe('buffer (paridade)', () => {
  test('push mantem ordem e descarta repetido e atrasado', () => {
    const b = new BufferColunas(10)
    expect(b.push({ ts: 3, mid: 10, ladder: [[2, 5, 1]] })).toBe(true)
    expect(b.push({ ts: 3, mid: 10, ladder: [[2, 5, 1]] })).toBe(true) // mesmo ts = atualiza
    expect(b.tamanho).toBe(1)
    expect(b.push({ ts: 2, mid: 9, ladder: [] })).toBe(false) // atrasado
    expect(b.descartes).toBe(1)
    expect(b.push({ ts: 4, mid: 11, ladder: [[1, 6, 2]] })).toBe(true)
    expect(b.tamanho).toBe(2)
    expect(b.ultima()?.ts).toBe(4)
  })

  test('enche e sobrescreve a coluna mais velha', () => {
    const b = new BufferColunas(3)
    for (let i = 1; i <= 5; i++) b.push({ ts: i, mid: 100 + i, ladder: [[2, 100, i]] })
    expect(b.tamanho).toBe(3)
    expect(b.total).toBe(5)
    expect([0, 1, 2].map((i) => b.em(i)?.ts)).toEqual([3, 4, 5])
    expect(b.em(-1)).toBeNull()
    expect(b.em(3)).toBeNull()
  })

  test('faixa de precos ignora mid e colunas vazias', () => {
    const b = new BufferColunas(10)
    b.push({ ts: 1, mid: 999999, ladder: [[2, 130, 1], [1, 145, 1]] })
    b.push({ ts: 2, mid: null, ladder: [] })
    expect(b.faixaPrecos()).toEqual({ lo: 130, hi: 145 })
  })

  test('celulas descartam volume zero (nao pinta parede vazia)', () => {
    const b = new BufferColunas(4)
    b.push({ ts: 1, mid: 1, ladder: [[2, 10, 0], [2, 11, 7]] })
    expect(b.em(0)?.celulas).toEqual([[2, 11, 7]])
  })
})

describe('buffer (invariantes)', () => {
  test('ts repetido atualiza a MESMA coluna, nao duplica', () => {
    const b = new BufferColunas(4)
    b.push({ ts: 7, mid: 1, ladder: [[2, 10, 1]] })
    b.push({ ts: 7, mid: 2, ladder: [[2, 10, 9]] })
    expect(b.tamanho).toBe(1)
    expect(b.ultima()?.mid).toBe(2)
    expect(b.ultima()?.celulas).toEqual([[2, 10, 9]])
  })

  test('ts ausente ou NaN nao entra, e nao conta como descarte', () => {
    const b = new BufferColunas(4)
    expect(b.push({ ts: Number.NaN })).toBe(false)
    expect(b.tamanho).toBe(0)
    expect(b.descartes).toBe(0)
    expect(b.vazio()).toBe(true)
  })

  test('capacidade minima e 2; faixa devolve null com um preco so', () => {
    const b = new BufferColunas(0)
    expect(b.capacidade).toBe(2)
    b.push({ ts: 1, mid: 1, ladder: [[2, 10, 1]] })
    expect(b.faixaPrecos()).toBeNull()
  })

  test('limpar zera tudo, inclusive o ts do ultimo snapshot', () => {
    const b = new BufferColunas(4)
    b.push({ ts: 5, mid: 1, ladder: [[2, 10, 1]] })
    b.limpar()
    expect(b.tamanho).toBe(0)
    expect(b.descartes).toBe(0)
    expect(b.push({ ts: 1, mid: 1, ladder: [] })).toBe(true)
  })

  test('volAgressivo preenche compra/venda e ausente mantem zero', () => {
    const b = new BufferColunas(4)
    b.push({ ts: 1, mid: 1, ladder: [] })
    b.push({ ts: 2, mid: 1, ladder: [], volAgressivo: { compra: 1200, venda: 800 } })
    expect([b.em(0)?.compra, b.em(0)?.venda]).toEqual([0, 0])
    expect([b.em(1)?.compra, b.em(1)?.venda]).toEqual([1200, 800])
  })

  test('deEstado converte o estado normalizado em entrada do ring', () => {
    const e = estado({ ts: 9, mid: 100, ladder: [['bid', 99, 3]], volAgressivo: { compra: 1, venda: 2 } })!
    expect(deEstado(e)).toEqual({
      ts: 9, mid: 100, ladder: [[2, 99, 3]], volAgressivo: { compra: 1, venda: 2 },
      volPorSegundo: null,   // core antigo não manda: fica null, não undefined
    })
  })

  // VOLUME DISCRETO POR SEGUNDO (23/11/2026)
  // O bookmap plotava a janela móvel de 30 s em cada coluna: rampa
  // decrescente e vazio à direita. Agora cada coluna pega o balde do SEU
  // segundo.
  test('coluna usa o volume do SEU segundo, não a janela móvel', () => {
    const b = new BufferColunas(10)
    // três segundos, volumes bem diferentes
    b.push({ ts: 100.2, volPorSegundo: [[100, 50, 10], [101, 5, 40], [102, 99, 1]] })
    b.push({ ts: 101.4, volPorSegundo: [[100, 50, 10], [101, 5, 40], [102, 99, 1]] })
    b.push({ ts: 102.7, volPorSegundo: [[100, 50, 10], [101, 5, 40], [102, 99, 1]] })

    expect([b.em(0)!.compra, b.em(0)!.venda]).toEqual([50, 10])
    expect([b.em(1)!.compra, b.em(1)!.venda]).toEqual([5, 40])
    expect([b.em(2)!.compra, b.em(2)!.venda]).toEqual([99, 1])
  })

  test('segundo sem negócio pinta zero, não herda o anterior', () => {
    const b = new BufferColunas(10)
    // o segundo 101 não existe na lista: ninguém agrediu ali
    b.push({ ts: 101.0, volPorSegundo: [[100, 50, 10], [102, 99, 1]] })
    const c = b.ultima()!
    expect([c.compra, c.venda]).toEqual([0, 0])
  })

  test('sem volPorSegundo cai na janela móvel (core antigo)', () => {
    const b = new BufferColunas(10)
    b.push({ ts: 50, volAgressivo: { compra: 7, venda: 3 } })
    const c = b.ultima()!
    expect([c.compra, c.venda]).toEqual([7, 3])
  })
})
