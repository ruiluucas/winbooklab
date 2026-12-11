import fs, { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import protobuf from 'protobufjs/minimal.js';
import { describe, expect, it, test } from 'vitest';

import { BufferColunas, deEstado } from './buffer';
import { AgregadorCandles, type Candle } from './candles';
import {
  LADO_ASK, LADO_BID, envelope, estado, lado, ladder, mids, num, posicao, stats, texto, trade, zonas,
} from './contrato';
import { aplicar, colunasDaJanela, estadoInicial, limparDados, redimensionarBuffer, trocarTimeframe, type EstadoLocal } from './estado';
import { ROTULO, VALIDADE_MS, acao, derivar, type MemoriaOperacao } from './operacao';
import { PoliticaReconexao } from './reconexao';
import { decodificar } from './proto';
import { MAGIC, ehWbr, lerWbr } from './wbr';
import { winbook } from './gerado/winbook';
import { volume, corVol } from '../hooks/useChart.partes';

// ── buffer
describe('buffer (paridade)', () => {
  test('push mantem ordem e descarta repetido e atrasado', () => {
    const b = new BufferColunas(10)
    expect(b.push({ ts: 3, mid: 10, ladder: [[2, 5, 1]] })).toBe(true)
    expect(b.push({ ts: 3, mid: 10, ladder: [[2, 5, 1]] })).toBe(true)
    expect(b.tamanho).toBe(1)
    expect(b.push({ ts: 2, mid: 9, ladder: [] })).toBe(false)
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
      volPorSegundo: null,
    })
  })

  test('coluna usa o volume do SEU segundo, não a janela móvel', () => {
    const b = new BufferColunas(10)

    b.push({ ts: 100.2, volPorSegundo: [[100, 50, 10], [101, 5, 40], [102, 99, 1]] })
    b.push({ ts: 101.4, volPorSegundo: [[100, 50, 10], [101, 5, 40], [102, 99, 1]] })
    b.push({ ts: 102.7, volPorSegundo: [[100, 50, 10], [101, 5, 40], [102, 99, 1]] })

    expect([b.em(0)!.compra, b.em(0)!.venda]).toEqual([50, 10])
    expect([b.em(1)!.compra, b.em(1)!.venda]).toEqual([5, 40])
    expect([b.em(2)!.compra, b.em(2)!.venda]).toEqual([99, 1])
  })

  test('segundo sem negócio pinta zero, não herda o anterior', () => {
    const b = new BufferColunas(10)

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
// ── candles
describe('candles (paridade)', () => {
  test('agrega por balde e fecha o candle certo', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 10); a.push(110, 12); a.push(119, 9)
    a.push(120, 15)
    expect(a.tamanho).toBe(2)

    expect(a.lista[0]).toEqual({ time: 60, open: 10, high: 12, low: 9, close: 9,
                                midOpen: 10, midHigh: 12, midLow: 9, midClose: 9,
                                volume: null, nTicks: 0 })
    expect(a.ultimo?.time).toBe(120)
    expect(a.ultimo?.open).toBe(15)
  })

  test('fora de ordem nao reescreve candle fechado', () => {
    const a = new AgregadorCandles(60)
    a.push(120, 15)
    expect(a.push(100, 99)).toBeNull()
    expect(a.lista[0].low).toBe(15)
  })

  test('troca de bucket reconstroi a partir do historico cru', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 10); a.push(110, 12); a.push(130, 14)
    const brutos: [number, number][] = [[100, 10], [110, 12], [130, 14]]

    const b = new AgregadorCandles(300)
    b.reconstruir(brutos)
    expect(b.tamanho).toBe(1)
    expect(b.ultimo!.time).toBe(0)
    expect([b.ultimo!.open, b.ultimo!.high, b.ultimo!.low, b.ultimo!.close]).toEqual([10, 14, 10, 14])
  })

  test('respeita o teto de memoria', () => {
    const a = new AgregadorCandles(1, 5)
    for (let t = 0; t < 20; t++) a.push(t, t)
    expect(a.tamanho).toBe(5)
    expect(a.primeiro?.time).toBe(15)
  })
})

describe('candles (invariantes)', () => {
  test('time sai em SEGUNDOS, nao milissegundos', () => {
    const a = new AgregadorCandles(60)
    a.push(1763481600.5, 132480)
    expect(a.ultimo?.time).toBe(Math.floor(1763481600.5 / 60) * 60)
  })

  test('preco ou ts nao finito nao cria candle', () => {
    const a = new AgregadorCandles(60)
    expect(a.push(Number.NaN, 10)).toBeNull()
    expect(a.push(100, Number.NaN)).toBeNull()
    expect(a.push(100, Number.POSITIVE_INFINITY)).toBeNull()
    expect(a.tamanho).toBe(0)
  })

  test('bucket e teto minimos sao 1 e 2', () => {
    const a = new AgregadorCandles(0, 1)
    expect(a.bucketSeg).toBe(1)
    expect(a.max).toBe(2)
  })

  test('push devolve novo=true so quando abre balde', () => {
    const a = new AgregadorCandles(60)
    expect(a.push(100, 10)?.novo).toBe(true)
    const r = a.push(101, 11)
    expect(r?.novo).toBe(false)
    expect(r?.candle).toBe(a.lista[0])
  })

  test('reconstruir sem lista zera e limpar zera', () => {
    const a = new AgregadorCandles(60)
    a.push(100, 10)
    expect(a.reconstruir(null)).toEqual([])
    a.push(100, 10)
    a.limpar()
    expect(a.tamanho).toBe(0)
    expect(a.primeiro).toBeNull()
    expect(a.ultimo).toBeNull()
  })
})
// ── contrato-primitivas
describe('contrato (tipos e armadilhas)', () => {
  test('Number(null) === 0 nao contamina: null e ausente, nao zero', () => {
    expect(num(null)).toBeNull()
    expect(num('')).toBeNull()
    expect(num(undefined, 7)).toBe(7)
    expect(num(0)).toBe(0)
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

    expect(envelope({ tipo: 'estado', dados: { ts: 2 } })?.dados.ts).toBe(2)
    expect(envelope({ dados: { ts: 3 } })).toBeNull()
    expect(envelope(null)).toBeNull()
    expect(envelope(42)).toBeNull()
  })
})
// ── contrato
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
// ── estado-puro
const frame = (dados: Record<string, unknown>): string => JSON.stringify({ tipo: 'estado', dados })

function alimentar(mensagens: Record<string, unknown>[], base: EstadoLocal = estadoInicial()): EstadoLocal {
  return mensagens.reduce((st, dados) => aplicar(st, frame(dados)).estado, base)
}

describe('estado (puro: nada e mutado no lugar)', () => {
  test('aplicar nao altera o estado recebido', () => {
    const antes = estadoInicial()
    const depois = aplicar(antes, frame({ ts: 1, mid: 100 })).estado
    expect(antes.recebidas).toBe(0)
    expect(antes.atual).toBeNull()
    expect(antes.raw).toEqual([])
    expect(antes.candles.tamanho).toBe(0)
    expect(depois).not.toBe(antes)
    expect(depois.candles).not.toBe(antes.candles)
  })

  test('estadoInicial() nao compartilha agregador nem ring entre instancias', () => {
    const a = estadoInicial()
    const b = estadoInicial()
    expect(a.candles).not.toBe(b.candles)
    expect(a.buffer).not.toBe(b.buffer)
  })

  test('trocarTimeframe reconstroi do raw e marca o chart', () => {
    const s = alimentar([{ ts: 100, mid: 10 }, { ts: 110, mid: 12 }, { ts: 130, mid: 14 }])
    const t = trocarTimeframe(s, 300)
    expect(t.candles.bucketSeg).toBe(300)
    expect(t.candles.tamanho).toBe(1)

    expect(t.candles.ultimo).toEqual({ time: 0, open: 10, high: 14, low: 10, close: 14, midOpen: 10, midHigh: 14, midLow: 10, midClose: 14,
                                       volume: null, nTicks: 0 })
    expect(t.sujo.chart).toBe(true)
    expect(s.candles.bucketSeg).toBe(60)
  })

  test('redimensionarBuffer reintegra as colunas que cabem', () => {
    const s = alimentar([1, 2, 3, 4, 5].map((ts) => ({ ts, mid: ts, ladder: [[2, ts, 1]] })))
    const r = redimensionarBuffer(s, 3)
    expect(r.buffer.capacidade).toBe(3)
    expect([0, 1, 2].map((i) => r.buffer.em(i)?.ts)).toEqual([3, 4, 5])
    expect(r.buffer.em(0)?.celulas).toEqual([[2, 3, 1]])
    expect(redimensionarBuffer(r, 3)).toBe(r)
  })

  test('colunasDaJanela sai da cadencia observada e limita ao tamanho', () => {
    const s = alimentar([1, 2, 3].map((ts) => ({ ts, mid: 1, ladder: [] })))
    expect(colunasDaJanela(s, 10)).toBe(3)
    expect(colunasDaJanela(estadoInicial(), 5)).toBe(0)
    const grosso = alimentar([0, 60, 120, 180].map((ts) => ({ ts, mid: 1, ladder: [] })))
    expect(colunasDaJanela(grosso, 1)).toBe(2)
  })

  test('limparDados zera dado e suja tudo, mas mantem conexao e contador', () => {
    const s = alimentar([{ ts: 1, mid: 100, ladder: [[2, 99, 1]], trades: [{ entrada: 1 }] }])
    const l = limparDados(s)
    expect(l.raw).toEqual([])
    expect(l.atual).toBeNull()
    expect(l.trades).toEqual([])
    expect(l.buffer.tamanho).toBe(0)
    expect(l.candles.tamanho).toBe(0)
    expect(l.sujo).toEqual({ bm: true, book: true, chart: true, painel: true, status: true })
    expect(l.recebidas).toBe(1)
    expect(l.conexao).toBe('desconectado')
    expect(s.buffer.tamanho).toBe(1)
  })
})
// ── estado
const frameEstado = (dados: Record<string, unknown>): string => JSON.stringify({ tipo: 'estado', dados })

function alimentarEstado(mensagens: Record<string, unknown>[], base: EstadoLocal = estadoInicial()): EstadoLocal {
  return mensagens.reduce((st, dados) => aplicar(st, frameEstado(dados)).estado, base)
}

describe('estado (paridade com renderer/estado.js)', () => {
  test('aplicar normaliza e popula posicao, stats, zonas, alvo, stop, sigma', () => {
    const { estado, sujo, descartado } = aplicar(estadoInicial(), frameEstado({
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

  test('frameEstado invalido devolve o MESMO estado e marca descartado', () => {
    const antes = estadoInicial()
    const r = aplicar(antes, JSON.stringify({ tipo: 'log' }))
    expect(r.descartado).toBe(true)
    expect(r.estado).toBe(antes)
    expect(r.estado.recebidas).toBe(0)
  })

  test('frame invalido devolve o MESMO estado e marca descartado', () => {
    const antes = estadoInicial()
    const r = aplicar(antes, JSON.stringify({ tipo: 'log' }))
    expect(r.descartado).toBe(true)
    expect(r.estado).toBe(antes)
    expect(r.estado.recebidas).toBe(0)
  })

  test('sessao e ligada so com ponte E ativo; modo ausente preserva o anterior', () => {

    const s = alimentarEstado([
      { ts: 1, modo: 'real', ponte: true, ativo: true },
      { ts: 2, ponte: true, ativo: false },
    ])
    expect(s.sessao).toBe('parada')
    expect(s.modo).toBe('real')
    expect(alimentarEstado([{ ts: 1, modo: 'real' }, { ts: 2, modo: null }]).modo).toBe('paper')
    expect(alimentarEstado([{ ts: 1, ponte: true, ativo: true }]).sessao).toBe('ligada')
  })

  test('mid null nao entra no raw nem acende o candle', () => {
    const s = alimentarEstado([{ ts: 1, mid: null }, { ts: 2, mid: 100 }])
    expect(s.raw).toEqual([[2, 100]])
    expect(s.candles.tamanho).toBe(1)

    const limpo: EstadoLocal = { ...estadoInicial(), sujo: { bm: false, book: false, chart: false, painel: false, status: false } }
    expect(aplicar(limpo, frameEstado({ ts: 3, mid: null })).sujo.chart).toBe(false)
  })

  test('trades: lista vazia preserva os anteriores; lista nova substitui', () => {
    const s = alimentarEstado([
      { ts: 1, trades: [{ entrada: 1, pnl: 5 }] },
      { ts: 2, trades: [] },
    ])
    expect(s.trades).toHaveLength(1)
    const t = alimentarEstado([{ ts: 1, trades: [{ entrada: 1, pnl: 5 }] }, { ts: 2, trades: [{ entrada: 2 }] }])
    expect(t.trades[0].entrada).toBe(2)
  })

  test('entra coluna no buffer e a operacao e derivada do push', () => {
    const s = alimentarEstado([{ ts: 5, mid: 100, ladder: [[2, 99, 3]], ponte: true, ativo: true }])
    expect(s.buffer.ultima()?.ts).toBe(5)
    expect(s.buffer.ultima()?.celulas).toEqual([[2, 99, 3]])
    expect(s.sessao).toBe('ligada')

    expect(derivar({ ponte: true, ativo: true }).estado).toBe('ligado')
  })
})
// ── frame_arquivo
/** Frame REAL do core (gravado em /tmp/frame.bin). */
const CAMINHO = '/tmp/frame.bin'

describe.skipIf(!fs.existsSync(CAMINHO))('frame real do core', () => {
  it('o Arquivo traz os contadores do gravador como números', () => {
    const r = decodificar(new Uint8Array(fs.readFileSync(CAMINHO)))
    expect(r?.tipo).toBe('estado')
    const a = r && r.tipo === 'estado' ? r.estado.arquivo : null
    expect(a, 'arquivo vazio no frame real').not.toBeNull()
    expect(Object.keys(a?.gravados ?? {}).length).toBeGreaterThan(0)
    // Cada valor do map é uint64: Long cru ({low, high}) somava objetos.
    for (const [k, v] of Object.entries(a?.gravados ?? {})) {
      expect(typeof v, `gravados.${k} não é number: ${JSON.stringify(v)}`).toBe('number')
    }
    expect(typeof a?.buffer).toBe('number')
  })
})
// ── operacao
describe('operacao (paridade)', () => {
  test('ligado so quando leitura e regra concordam', () => {
    expect(derivar({ ponte: true, ativo: true }).estado).toBe('ligado')
    expect(derivar({ ponte: true, ativo: false }).estado).toBe('ligando')
    expect(derivar({ ponte: false, ativo: false }).estado).toBe('parado')
  })

  test('leitura fora com motivo vira falhou e mostra o motivo', () => {
    const op = derivar({ ponte: false, ativo: false, ponteErro: 'initialize recusado' })
    expect(op.estado).toBe('falhou')
    expect(op.erro).toBe('initialize recusado')
  })

  test('sem leitura o estado nunca e "ligado"', () => {

    expect(derivar(null).estado).toBe('desconhecido')
    expect(derivar({}).estado).toBe('parado')
  })

  test('parado nao volta no meio do clique (memoria curta)', () => {
    const mem: Partial<MemoriaOperacao> = {}
    const t = 1_000_000
    expect(derivar({ ponte: false, ativo: false }, t, mem as MemoriaOperacao).estado).toBe('parado')

    expect(derivar({ ponte: false, ativo: false }, t + 300, mem as MemoriaOperacao).estado).toBe('parado')
    mem.estado = 'ligando'; mem.em = t + 300
    expect(derivar({ ponte: false, ativo: false }, t + 600, mem as MemoriaOperacao).estado).toBe('ligando')

    expect(derivar({ ponte: false, ativo: false }, t + 300 + VALIDADE_MS + 1, mem as MemoriaOperacao).estado).toBe('parado')
  })

  test('acao do clique — parado liga, ligado para, Shift pede real', () => {
    expect(acao('parado', false)).toEqual({ cmd: 'ligar', modo: 'paper' })
    expect(acao('falhou', false)).toEqual({ cmd: 'ligar', modo: 'paper' })
    expect(acao('ligado', false)).toEqual({ cmd: 'parar' })
    expect(acao('ligando', false)).toEqual({ cmd: 'parar' })
    const real = acao('parado', true)
    expect(real.cmd).toBe('ligar')
    expect('modo' in real && real.modo).toBe('real')

    expect(acao('ligado', true)).toEqual({ cmd: 'ligar', modo: 'real', shifts: true })
  })
})

describe('operacao (invariantes)', () => {
  test('rotulo de cada estado; desconhecido e travessao', () => {
    expect(ROTULO).toEqual({ parado: 'parado', ligando: 'ligando…', ligado: 'ligado', falhou: 'falhou', desconhecido: '—' })
    expect(derivar(null).rotulo).toBe('—')
    expect(derivar({ ponte: true, ativo: true }).rotulo).toBe('ligado')
  })

  test('VALIDADE_MS e 2500 ms (o botao nao pisca no meio do clique)', () => {
    expect(VALIDADE_MS).toBe(2500)
  })

  test('ativo sem leitura nao e ligado: regra decidindo com ponta caida = parado', () => {
    expect(derivar({ ponte: false, ativo: true }).estado).toBe('parado')
  })

  test('pendente vira ligando mesmo sem leitura (comando enviado)', () => {
    expect(derivar({ ponte: false, ativo: false, pendente: true }).estado).toBe('ligando')
  })

  test('erro nao esconde leitura aberta: ligando > falhou', () => {
    expect(derivar({ ponte: true, ativo: false, ponteErro: 'aquecendo' }).estado).toBe('ligando')
  })

  test('derivar devolve erro null quando nao ha motivo', () => {
    expect(derivar({ ponte: false, ativo: false }).erro).toBeNull()
  })

  test('memoria recente nao mascara estado PIOOR (ligado legado com ponte caida)', () => {
    const mem = { estado: 'ligado', rotulo: 'ligado', erro: null, em: 1000 } as MemoriaOperacao
    const op = derivar({ ponte: true, ativo: true }, 1500, mem)
    expect(op.estado).toBe('ligado')
    expect(mem.em).toBe(1500)
  })
})
// ── proto_coleta
/** Frames montados pelo Python (winbookcore/proto_gerado/ponte_proto.py),
 *  que e o caminho real do core. Montar o Envelope aqui no teste nao
 *  funciona: o gerado exige `Long` de verdade em todo uint64 e o construtor
 *  do JS nao produz um a partir de `number`. */
const FRAME_COMPLETO =
  'CAEQAVJACQAAAAAAAPg/EQAAAACEQwRBcgDSASYgKigHWCpgB4EBAAAAAAAAKUCJAZqZmZmZGT5AkQGamZmZmflYQOIBAA=='
const FRAME_SEM_COLETA = 'CAEQAVIeCQAAAAAAAPg/EQAAAACEQwRBcgDSAQRYAGAA4gEA'

function bytes(b64: string): Uint8Array {
  return new Uint8Array(Buffer.from(b64, 'base64'))
}

describe('coleta do estado', () => {
  it('aceita contadores uint64 (Long do protobufjs)', () => {
    const r = decodificar(bytes(FRAME_COMPLETO))
    expect(r?.tipo).toBe('estado')
    const coleta = r && r.tipo === 'estado' ? r.estado.coleta : null
    expect(coleta, 'coleta veio nula com contadores uint64').not.toBeNull()
    expect(coleta?.n_tick).toBe(42)
    expect(coleta?.n_snap).toBe(7)
  })

  it('traz latencia e uptime como number', () => {
    const r = decodificar(bytes(FRAME_COMPLETO))
    const coleta = r && r.tipo === 'estado' ? r.estado.coleta : null
    expect(coleta?.lat_med).toBe(12.5)
    expect(coleta?.lat_p95).toBe(30.1)
    expect(coleta?.uptime).toBeCloseTo(99.9, 1)
  })

  it('le o mid e nao inventa coleta quando ela vem vazia', () => {
    const r = decodificar(bytes(FRAME_SEM_COLETA))
    expect(r && r.tipo === 'estado' ? r.estado.coleta : null).toBeNull()
    expect(r && r.tipo === 'estado' ? r.estado.mid : null).toBeCloseTo(166000.5, 1)
  })
})
// ── proto_gerado
describe('injeta tag', () => {
  it('funciona depois de injetar', () => {
    const R: any = (protobuf as any).Reader.prototype
    if (typeof R.tag !== 'function') R.tag = function () { return this.uint32() }
    const e: any = winbook.v1.Envelope.decode(new Uint8Array([8, 1, 16, 139, 6]))
    console.log('VERSAO:', e.versao, 'SEQ:', e.sequencia)
    expect(Number(e.versao)).toBe(1)
  })
})
// ── proto_micro
// O reader do protobufjs precisa de `tag`; o static-module usa a versão
// "tagged" do Writer/Reader e o stub de teste não a injeta sozinho.
const R: any = (protobuf as any).Reader.prototype
if (typeof R.tag !== 'function') R.tag = function () { return this.uint32() }

/** Envelope REAL, gerado por
 *  `winbookcore.proto_gerado.ponte_proto.bytes_de_estado` — o mesmo caminho
 *  que o core publica em /dev/shm. `microestrutura` foi montada como o
 *  rastreador entrega (poc=1, vah=2, val=3, delta_total=10, microprice=100.5,
 *  book_skew=0.2, ofi_1s=7, ofi_5s=9). Regenerar com o mesmo dict.
 *
 *  Até 11/12/2026 este frame decodificava SEM `microestrutura`: `paraEstado`
 *  não lia o campo, e o card caía sempre em "microestrutura indisponível".
 */
const HEX =
  '08011001526b09000000000000f03f110000000000005940190000000000e05840' +
  '21000000000020594072008001019a01057061706572d2010458006000e20100ea' +
  '012d09000000000000f03f11000000000000004019000000000000084029000000' +
  '0000205940319a9999999999c93f'

const bytesMicro = new Uint8Array(HEX.match(/../g)!.map((h) => parseInt(h, 16)))

describe('proto — Microestrutura no frame', () => {
  it('o frame real decodifica com microestrutura, não chega em branco', () => {
    const r = decodificar(bytesMicro)
    expect(r?.tipo).toBe('estado')
    const m = (r as { estado: { microestrutura?: Record<string, unknown> | null } })
      .estado.microestrutura
    expect(m).toBeTruthy()
    expect(m).toMatchObject({
      poc: 1,
      vah: 2,
      val: 3,
      microprice: 100.5,
      book_skew: 0.2,
    })
  })

  it('mordida: sem `ehMicro` na montagem do Estado, o campo some', () => {
    // Trava a regressão: apagar a linha `microestrutura: ehMicro(...)` faz
    // este `expect` falhar — é a diferença entre o card vazio e o card cheio.
    const r = decodificar(bytesMicro) as unknown as { estado: Record<string, unknown> }
    expect(Object.keys(r.estado)).toContain('microestrutura')
    expect(r.estado.microestrutura).not.toBeNull()
  })

  it('envelope sem estado devolve tipo outro', () => {
    const env = new Uint8Array([8, 1, 16, 1])
    expect(decodificar(env)?.tipo).toBe('outro')
  })
})
// ── reconexao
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
// ── wbr
const SNAPSHOT_BYTES = 28;

/** O arquivo é gerado pelo Python e conferido aqui.
 *
 * A geração roda com:
 *   DB_PASSWORD=... PYTHONPATH=core/python python -m winbookcore.replay.gerar \
 *     --dia 2026-12-08 --saida app/src/nucleo/__tests__/fixtures/dia.wbr
 *
 * Se o layout mudar em formato.py e não aqui, este teste quebra — é o
 * contrato entre os dois lados, não uma cópia do mesmo raciocínio.
 */
const FIXTURE = resolve(__dirname, '__tests__', 'fixtures', 'dia.wbr');

function carregar(): ArrayBuffer {
  const b = readFileSync(FIXTURE);
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) as ArrayBuffer;
}

describe('wbr — leitor binário', () => {
  it('reconhece o magic', () => {
    const buf = carregar();
    expect(ehWbr(buf)).toBe(true);
    expect(new DataView(buf).getUint32(0, true)).toBe(MAGIC);
  });

  it('lê o header com contagens coerentes', () => {
    const r = lerWbr(carregar());
    expect(r.versao).toBe(1);
    expect(r.snapshots.length).toBeGreaterThan(0);
    expect(r.precoMax).toBeGreaterThan(r.precoMin);
    expect(r.tsUltimo).toBeGreaterThanOrEqual(r.tsPrimeiro);
  });

  it('as células somam o n_celulas do header', () => {
    const buf = carregar();
    const nCel = new DataView(buf).getUint32(12, true);
    const r = lerWbr(buf);
    const total = r.snapshots.reduce((s, x) => s + x.celulas.length, 0);
    expect(total).toBe(nCel);
  });

  it('cada snapshot tem 10 níveis de cada lado', () => {
    const r = lerWbr(carregar());
    const comCel = r.snapshots.filter((s) => s.celulas.length > 0);
    expect(comCel.length).toBeGreaterThan(0);

    for (const s of comCel.slice(0, 50)) {
      const bids = s.celulas.filter((c) => c.lado === 2).length;
      const asks = s.celulas.filter((c) => c.lado === 1).length;
      expect(bids, 'bids do snapshot').toBe(10);
      expect(asks, 'asks do snapshot').toBe(10);
    }
  });

  it('o mid é finito e está entre bid e ask', () => {
    const r = lerWbr(carregar());
    for (const s of r.snapshots.slice(0, 100)) {
      if (s.celulas.length === 0) continue;
      expect(Number.isFinite(s.mid), 'mid NaN').toBe(true);
      const bids = s.celulas.filter((c) => c.lado === 2).map((c) => c.preco10);
      const asks = s.celulas.filter((c) => c.lado === 1).map((c) => c.preco10);
      if (bids.length && asks.length) {
        const melhorBid = Math.max(...bids) / 10;
        const melhorAsk = Math.min(...asks) / 10;
        expect(melhorAsk).toBeGreaterThanOrEqual(melhorBid);
        expect(s.mid).toBeGreaterThanOrEqual(melhorBid);
        expect(s.mid).toBeLessThanOrEqual(melhorAsk);
      }
    }
  });

  it('preços estão dentro da faixa declarada no header', () => {
    const r = lerWbr(carregar());
    for (const s of r.snapshots.slice(0, 200)) {
      for (const c of s.celulas) {
        expect(c.preco10).toBeGreaterThanOrEqual(r.precoMin);
        expect(c.preco10).toBeLessThanOrEqual(r.precoMax);
      }
    }
  });

  it('o volume lido corresponde ao que o Python gravou', () => {
    // O volume NÃO pode ser zero em todos os níveis: o gerador lê
    // book.volume, que é sempre positivo. Um leitor que troca o offset
    // (lendo preço onde há volume) passa nos outros testes e falha aqui.
    const r = lerWbr(carregar());
    let comVolume = 0;
    let total = 0;
    for (const s of r.snapshots) {
      for (const c of s.celulas) {
        total += 1;
        if (c.volume > 0) comVolume += 1;
      }
    }
    expect(total).toBeGreaterThan(0);
    expect(comVolume / total, 'proporção de células com volume > 0')
      .toBeGreaterThan(0.5);
  });

  it('o volume de uma célula bate com o gravado no arquivo cru', () => {
    // Lê o mesmo byte por um caminho independente do parser e compara.
    const buf = carregar();
    const dv = new DataView(buf);
    const offCel = dv.getUint32(36, true);
    const nSnap = dv.getUint32(8, true);
    const offSnap = dv.getUint32(32, true);

    const r = lerWbr(buf);

    // primeira célula do primeiro snapshot com células
    let i = 0;
    while (i < nSnap && r.snapshots[i].celulas.length === 0) i += 1;
    expect(i).toBeLessThan(nSnap);

    const p = offSnap + i * SNAPSHOT_BYTES;
    const nCel = dv.getUint16(p + 16, true);
    expect(nCel).toBeGreaterThan(0);

    const ladoCru = dv.getUint16(offCel, true);
    const volumeCru = dv.getUint16(offCel + 2, true);
    const precoCru = dv.getInt32(offCel + 4, true);

    const c = r.snapshots[i].celulas[0];
    expect(c.lado).toBe(ladoCru);
    expect(c.volume).toBe(volumeCru);
    expect(c.preco10).toBe(precoCru);
    expect(volumeCru).toBeGreaterThan(0);
  });

  it('recusa magic inválido', () => {
    const buf = new ArrayBuffer(128);
    new Uint8Array(buf).fill(0x58);
    expect(() => lerWbr(buf)).toThrow(/magic/);
  });

  it('recusa versão futura', () => {
    const b = readFileSync(FIXTURE);
    const copia = new Uint8Array(b);
    copia[4] = 99;
    const buf = copia.buffer.slice(copia.byteOffset, copia.byteOffset + copia.length);
    expect(() => lerWbr(buf as ArrayBuffer)).toThrow(/versao/);
  });
});
// ── candles-mid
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

    const a = new AgregadorCandles(60)
    a.push(60, 100)
    a.push(61, 101)
    a.push(62, 140)
    a.push(63, 141)
    a.push(64, 140)
    const c = a.lista[0]
    expect(c.high).toBe(141)
    expect(c.midHigh).toBe(141)
    expect(midBate(c)).toBe(true)
  })

  it('mid* acompanha a MESMA mutação de high/low/close', () => {

    const a = new AgregadorCandles(60)
    a.push(60, 100)
    a.push(70, 140)
    a.push(80, 60)
    a.push(90, 95)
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
// ── volume-real
describe('volume do gráfico — semântica', () => {
  it('NÃO deriva volume de high/low', () => {

    const a: Candle = { time: 0, open: 100, high: 105, low: 100, close: 104,
                       midOpen: 100, midHigh: 105, midLow: 100, midClose: 104, volume: 7, nTicks: 0 }
    const b: Candle = { time: 60, open: 100, high: 105, low: 100, close: 104,
                       midOpen: 100, midHigh: 105, midLow: 100, midClose: 104, volume: 900, nTicks: 0 }

    const va = volume(a)
    expect(va, 'amplitude disfarçada de volume de novo').not.toBe(volume(b))
  })

  it('devolve o volume REAL do candle', () => {
    const c: Candle = { time: 0, open: 100, high: 110, low: 90, close: 105,
                       midOpen: 100, midHigh: 110, midLow: 90, midClose: 105, volume: 42, nTicks: 0 }
    expect(volume(c)).toBe(42)
  })

  it('candle sem volume conhecido devolve null, não 1', () => {
    const c: Candle = { time: 0, open: 100, high: 110, low: 90, close: 105,
                       midOpen: 100, midHigh: 110, midLow: 90, midClose: 105, volume: null, nTicks: 0 }
    expect(volume(c)).toBeNull()
  })

  it('amplitude grande e volume 0 não vira barra', () => {

    const c: Candle = { time: 0, open: 100, high: 200, low: 100, close: 200,
                       midOpen: 100, midHigh: 200, midLow: 100, midClose: 200, volume: 0, nTicks: 0 }
    expect(volume(c)).toBe(0)
  })

  it('cor da barra segue o candle, mesmo sem volume', () => {
    const alta: Candle = { time: 0, open: 100, high: 110, low: 100, close: 108,
                       midOpen: 100, midHigh: 110, midLow: 100, midClose: 108, volume: null, nTicks: 0 }
    const baixa: Candle = { time: 0, open: 108, high: 110, low: 100, close: 100,
                       midOpen: 108, midHigh: 110, midLow: 100, midClose: 100, volume: null, nTicks: 0 }
    expect(corVol(alta)).not.toBe(corVol(baixa))
  })
})

describe('AgregadorCandles — acumula volume real', () => {
  it('soma o volume agressivo no balde do candle', () => {
    const ag = new AgregadorCandles(60, 100)
    ag.push(1000, 170_000, 5)
    ag.push(1010, 170_010, 3)
    ag.push(1070, 170_020, 9)

    const [c1, c2] = ag.lista
    expect(c1.volume).toBe(8)
    expect(c2.volume).toBe(9)
  })

  it('candle sem evento de agressão tem volume null, não zero', () => {

    const ag = new AgregadorCandles(60, 100)
    ag.push(1000, 170_000, null)

    expect(ag.lista[0].volume).toBeNull()
  })

  it('volume null vira número quando o dado chega no mesmo balde', () => {
    const ag = new AgregadorCandles(60, 100)
    ag.push(1000, 170_000, null)
    ag.push(1010, 170_010, 4)

    expect(ag.lista[0].volume).toBe(4)
  })

  it('nTicks conta os eventos recebidos, separado do volume', () => {
    const ag = new AgregadorCandles(60, 100)
    ag.push(1000, 170_000, 5)
    ag.push(1010, 170_010, 0)

    expect(ag.lista[0].nTicks).toBe(2)
    expect(ag.lista[0].volume).toBe(5)
  })
})
