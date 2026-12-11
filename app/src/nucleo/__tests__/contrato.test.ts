
import { describe, expect, test } from 'vitest'
import { envelope, estado, ladder } from '../contrato'

describe('contrato (paridade com nucleo.test.js)', () => {
  test('mensagem completa do contrato e normalizada', () => {
    const e = estado({
      ts: 1763481600.5,
      mid: 132480,
      ladder: [['ask', 132485, '12'], ['bid', 132475, 30]],
      zonas: [[132400, 132450]],
      pernadas: 3,
      alvo: 80,
      stop: 40,
      posicao: { entrada: 132480, direcao: 1, alvoPreco: 132560, stopPreco: 132440 },
      trades: [{ entrada: 132400, saida: 132480, pnl: 80, motivo: 'alvo', dur: 42 }],
      stats: { n: 7, total: 210, mediana: 30, acerto: 57.1 },
      sigma: 12.4,
    })!
    expect(e.ts).toBe(1763481600.5)
    expect(e.mid).toBe(132480)
    expect(e.ladder).toEqual([[1, 132485, 12], [2, 132475, 30]])
    expect(e.pernadas).toBe(3)
    expect(e.posicao?.direcao).toBe(1)
    expect(e.stats.n).toBe(7)
    expect(e.sigma).toBe(12.4)
  })

  test('posicao null continua null e campos faltando viram padrao', () => {
    const e = estado({ ts: 1, mid: 100, posicao: null })!
    expect(e.posicao).toBeNull()
    expect(e.trades).toEqual([])
    expect(e.stats).toEqual({ n: 0, total: 0, mediana: 0, acerto: 0 })
    expect(e.alvo).toBeNull()
  })

  test('arquivo: os contadores do gravador chegam ao painel', () => {
    // O defeito: o core manda {buffer, decisoes, descartados, gravados,
    // conectado} e o normalizador descartava tudo — o painel mostrava "0"
    // em Gravado e "--" em Buffer/Descartados com o gravador ativo.
    const e = estado({
      ts: 1, mid: 100,
      arquivo: {
        buffer: 37, decisoes: 4, descartados: 2,
        gravados: { book: 1200, tick: 880, agregado: 60, decisao: 0 },
        conectado: true, erro: null,
      },
    })!
    expect(e.arquivo?.buffer).toBe(37)
    expect(e.arquivo?.decisoes).toBe(4)
    expect(e.arquivo?.descartados).toBe(2)
    expect(e.arquivo?.gravados).toEqual({ book: 1200, tick: 880, agregado: 60, decisao: 0 })
    expect(e.arquivo?.conectado).toBe(true)
  })

  test('arquivo ausente nao inventa gravador', () => {
    const e = estado({ ts: 1, mid: 100 })!
    expect(e.arquivo).toBeNull()
  })

  test('sem ts a mensagem e descartada (nao existe coluna sem tempo)', () => {
    expect(estado({ mid: 1 })).toBeNull()
    expect(estado({ ts: 'abc', mid: 1 })).toBeNull()
    expect(estado(null)).toBeNull()
  })

  test('envelope aceita string, rejeita tipo desconhecido e lixo', () => {
    const ok = envelope(JSON.stringify({ tipo: 'estado', dados: { ts: 5, mid: 9 } }))
    expect(ok?.dados.ts).toBe(5)
    expect(envelope('{"tipo":"log"}')).toBeNull()
    expect(envelope('nao e json')).toBeNull()
    expect(envelope({ tipo: 'estado', dados: {} })).toBeNull()
  })

  test('ativo/ponte/ponte_erro fazem parte do contrato', () => {
    const e = estado({ ts: 1, ativo: true, ponte: true, ponte_erro: null })!
    expect(e.ativo).toBe(true)
    expect(e.ponte).toBe(true)
    expect(e.ponteErro).toBeNull()
  })

  test('modo sai normalizado em minusculo e paper por padrao', () => {
    expect(estado({ ts: 1, modo: 'REAL' })!.modo).toBe('real')
    expect(estado({ ts: 1 })!.modo).toBe('paper')
  })

  test('ativo so vira true com booleano; ponte ausente/vazia = fora', () => {
    const e = estado({ ts: 1, ativo: 'sim', ponte: '' })!
    expect(e.ativo).toBe(false)
    expect(e.ponte).toBe(false)
  })

  test('ladder tolera linha quebrada sem derrubar o resto', () => {
    const l = ladder([['bid', 10, 5], ['x', 11, 1], [1, null, 3], ['ask', 12, 2], 'lixo'])
    expect(l).toEqual([[2, 10, 5], [1, 12, 2]])
  })
})
