// candles-mid.test.ts — o contrato `mid*` do Candle (05/12/2026, passo 1).
//
// O QUE ESTES TESTES PROTEGEM
//   `open/high/low/close` sempre foram MID, mas o nome não dizia isso. Agora
//   existem `midOpen/midHigh/midLow/midClose` como o MESMO valor, com o nome
//   correto — para que o passo 2 (série `last` como principal) tenha para onde
//   apontar sem que ninguém precise adivinhar qual campo é qual.
//
//   A regra é: `midX === X`, SEMPRE, em todo candle de todo caminho. Não é
//   "quase igual" e não é tolerância — é cópia no ponto de criação.
//
//   Se este teste quebrar, alguém ligou `mid*` a uma segunda agregação. Isso é
//   exatamente a "duas fontes de verdade para o mesmo preço" que o passo 1
//   existe para evitar.
import { describe, expect, it } from 'vitest'
import { AgregadorCandles } from './candles'
import type { Candle } from './candles'

/** Todos os quatro `mid*` batem com os quatro legados. */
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
    // POR QUE ESTE CASO EXISTE (05/12/2026)
    //   A primeira versão deste arquivo passou com um defeito injetado
    //   (`if (preco > u.midHigh + 1)`). O caso anterior subia 100→140 direto,
    //   e um deslocamento de 1 ponto não errava o resultado final. Um teste
    //   que não distingue `>` de `> +1` não prova que a cópia é fiel.
    //
    //   Aqui o high é atingido por UM ponto: 100, 101, 140, 141, 140. Se a
    //   comparação ganhar qualquer folga, midHigh para em 140 e o teste cai.
    const a = new AgregadorCandles(60)
    a.push(60, 100)
    a.push(61, 101)  // high = 101, um ponto acima
    a.push(62, 140)
    a.push(63, 141)  // high = 141, um ponto acima
    a.push(64, 140)
    const c = a.lista[0]
    expect(c.high).toBe(141)
    expect(c.midHigh).toBe(141)
    expect(midBate(c)).toBe(true)
  })

  it('mid* acompanha a MESMA mutação de high/low/close', () => {
    // Sobe, desce abaixo da abertura, e fecha no meio — exercita os três
    // ramos de atualização na mesma linha de código.
    //
    // Os timestamps ficam TODOS em 60..119: o balde é de 60 s e `push(120,...)`
    // abriria um candle novo (o agregador faz isso de propósito). Errar o
    // balde aqui foi o primeiro defeito deste teste — o código estava certo.
    const a = new AgregadorCandles(60)
    a.push(60, 100)
    a.push(70, 140) // novo high
    a.push(80, 60)  // novo low
    a.push(90, 95)  // close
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
    // O valor que chega mais perto de volume: se midOpen virasse volume,
    // valeria 907 e o preço seria 100. Está separado.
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
    // E os valores são os da agregação, não um segundo cálculo:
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
