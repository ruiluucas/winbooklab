// estado.ts portado: sem singleton, `aplicar(estado, frame)` devolve estado novo.
// Os casos abaixo foram confirmados contra a implementacao (inclusive os que
// parecem "errados" — eles documentam uma armadilha real, ver cada comentario).
import { describe, expect, test } from 'vitest'
import { aplicar, estadoInicial, type EstadoLocal } from '../estado'
import { derivar } from '../operacao'

const frame = (dados: Record<string, unknown>): string => JSON.stringify({ tipo: 'estado', dados })

function alimentar(mensagens: Record<string, unknown>[], base: EstadoLocal = estadoInicial()): EstadoLocal {
  return mensagens.reduce((st, dados) => aplicar(st, frame(dados)).estado, base)
}

describe('estado (paridade com renderer/estado.js)', () => {
  test('aplicar normaliza e popula posicao, stats, zonas, alvo, stop, sigma', () => {
    const { estado, sujo, descartado } = aplicar(estadoInicial(), frame({
      ts: 10, mid: 100,
      ladder: [['bid', 99, 5]],
      zonas: [[90, 95]],
      pernadas: 2, alvo: 80, stop: 40, sigma: 12.4,
      posicao: { entrada: 100, direcao: 1 },
      trades: [{ entrada: 100, saida: 110, pnl: 10, motivo: 'alvo', dur: 3 }],
      stats: { n: 4, total: 40, mediana: 10, acerto: 50 },
      ativo: true, ponte: true, modo: 'REAL',
    }))
    expect(descartado).toBe(false)
    expect(estado.atual?.ts).toBe(10)
    expect(estado.posicao?.entrada).toBe(100)
    expect(estado.stats?.n).toBe(4)
    expect(estado.zonas).toEqual([[90, 95]])
    expect(estado.pernadas).toBe(2)
    expect(estado.alvo).toBe(80)
    expect(estado.stop).toBe(40)
    expect(estado.sigma).toBe(12.4)
    expect(estado.trades).toHaveLength(1)
    expect(estado.modo).toBe('real')
    expect(estado.recebidas).toBe(1)
    expect(sujo).toEqual({ bm: true, book: true, chart: true, painel: true, status: true })
  })

  test('frame invalido devolve o MESMO estado e marca descartado', () => {
    const antes = estadoInicial()
    const r = aplicar(antes, JSON.stringify({ tipo: 'log' }))
    expect(r.descartado).toBe(true)
    expect(r.estado).toBe(antes)
    expect(r.estado.recebidas).toBe(0)
  })

  test('sessao e ligada so com ponte E ativo; modo ausente preserva o anterior', () => {
    // 1) push que NAO fala de modo nao derruba o 'real' ja confirmado
    // 2) modo: null explicito volta ao padrao do contrato ('paper')
    const s = alimentar([
      { ts: 1, modo: 'real', ponte: true, ativo: true },
      { ts: 2, ponte: true, ativo: false },
    ])
    expect(s.sessao).toBe('parada')
    expect(s.modo).toBe('real')
    expect(alimentar([{ ts: 1, modo: 'real' }, { ts: 2, modo: null }]).modo).toBe('paper')
    expect(alimentar([{ ts: 1, ponte: true, ativo: true }]).sessao).toBe('ligada')
  })

  test('mid null nao entra no raw nem acende o candle', () => {
    const s = alimentar([{ ts: 1, mid: null }, { ts: 2, mid: 100 }])
    expect(s.raw).toEqual([[2, 100]])
    expect(s.candles.tamanho).toBe(1)
    // o chart chega sujo do estadoInicial (primeira pintura); mid null NAO
    // re-suja depois que a tela foi desenhada
    const limpo: EstadoLocal = { ...estadoInicial(), sujo: { bm: false, book: false, chart: false, painel: false, status: false } }
    expect(aplicar(limpo, frame({ ts: 3, mid: null })).sujo.chart).toBe(false)
  })

  test('trades: lista vazia preserva os anteriores; lista nova substitui', () => {
    const s = alimentar([
      { ts: 1, trades: [{ entrada: 1, pnl: 5 }] },
      { ts: 2, trades: [] },
    ])
    expect(s.trades).toHaveLength(1)
    const t = alimentar([{ ts: 1, trades: [{ entrada: 1, pnl: 5 }] }, { ts: 2, trades: [{ entrada: 2 }] }])
    expect(t.trades[0].entrada).toBe(2)
  })

  test('entra coluna no buffer e a operacao e derivada do push', () => {
    const s = alimentar([{ ts: 5, mid: 100, ladder: [[2, 99, 3]], ponte: true, ativo: true }])
    expect(s.buffer.ultima()?.ts).toBe(5)
    expect(s.buffer.ultima()?.celulas).toEqual([[2, 99, 3]])
    expect(s.sessao).toBe('ligada')
    // `derivar` normaliza `ponte` sozinho: aqui ela vem boolean (contrato).
    expect(derivar({ ponte: true, ativo: true }).estado).toBe('ligado')
  })
})
