// Primitivas do contrato: num, texto, lado, zones, trade, stats, posicao, mids.
// Separado de contrato.test.ts, que cobre o payload completo e o envelope.
//
// A armadilha central aqui e `Number(null) === 0`: se null virasse zero, um
// preco ausente entraria no grafico como se fosse dado.
import { describe, expect, test } from 'vitest'
import { envelope, estado, lado, mids, num, posicao, stats, texto, trade, zonas, LADO_ASK, LADO_BID } from '../contrato'

describe('contrato (tipos e armadilhas)', () => {
  test('Number(null) === 0 nao contamina: null e ausente, nao zero', () => {
    expect(num(null)).toBeNull()
    expect(num('')).toBeNull()
    expect(num(undefined, 7)).toBe(7)
    expect(num(0)).toBe(0) // zero explicito do servidor continua zero
    expect(num('abc')).toBeNull()
    expect(num('12.5')).toBe(12.5)
  })

  test('lado: 1 = ASK (venda), 2 = BID (compra) — inverter troca compra por venda', () => {
    expect(LADO_ASK).toBe(1)
    expect(LADO_BID).toBe(2)
    expect(lado(2)).toBe(2)
    expect(lado('bid')).toBe(2)
    expect(lado('compra')).toBe(2)
    expect(lado(1)).toBe(1)
    expect(lado('ask')).toBe(1)
    expect(lado('venda')).toBe(1)
    expect(lado(3)).toBe(0)
  })

  test('texto: vazio vira padrao, nunca a string "undefined"', () => {
    expect(texto('  x  ')).toBe('x')
    expect(texto('')).toBeNull()
    expect(texto(undefined, 'padrao')).toBe('padrao')
    expect(texto(0)).toBe('0')
  })

  test('zonas ordenam lo/hi e descartam valores nulos', () => {
    expect(zonas([[132450, 132400], [null, 5], [1, 2, 3], 'x'])).toEqual([[132400, 132450], [1, 2]])
    expect(zonas(null)).toEqual([])
  })

  test('trade e stats: objeto ausente ainda sai no formato estavel', () => {
    expect(trade(null)).toBeNull()
    expect(trade({})).toEqual({ entrada: null, saida: null, pnl: null, motivo: '', dur: null })
    expect(stats(undefined)).toEqual({ n: 0, total: 0, mediana: 0, acerto: 0 })
  })

  test('posicao exige entrada; sem entrada nao ha posicao', () => {
    expect(posicao({ direcao: 1 })).toBeNull()
    expect(posicao({ entrada: 10 })).toEqual({ entrada: 10, direcao: 0, alvoPreco: null, stopPreco: null })
  })

  test('mids filtra nulos preservando ordem', () => {
    expect(mids([1, null, '3', '', 4])).toEqual([1, 3, 4])
    expect(mids('x')).toEqual([])
  })

  test('volAgressivo opcional: ausente vira null, presente vira numero', () => {
    expect(estado({ ts: 1 })!.volAgressivo).toBeNull()
    expect(estado({ ts: 1, volAgressivo: { compra: '1200' } })!.volAgressivo).toEqual({ compra: 1200, venda: 0 })
  })

  test('envelope rejeita frame SEM tipo — mesmo trazendo dados validos', () => {
    // `{dados: {ts}}` (dado solto) e aceito por `estado()`, nao por `envelope()`:
    // envelope existe para o frame cru, que sempre declara o tipo.
    expect(envelope({ tipo: 'estado', dados: { ts: 2 } })?.dados.ts).toBe(2)
    expect(envelope({ dados: { ts: 3 } })).toBeNull()
    expect(envelope(null)).toBeNull()
    expect(envelope(42)).toBeNull()
  })
})
