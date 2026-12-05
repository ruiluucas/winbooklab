// A `aplicar` do gráfico não pode reenviar a série inteira a cada frame.
//
// O DEFEITO (05/12/2026, "o gráfico às vezes dá uma travada")
//
//   `store/analise.ts:23` cria o agregador com `new AgregadorCandles(60, 6000)`
//   — até SEIS MIL candles. E `useChart.aplicar` roda a cada push do WebSocket
//   (~5-10/s). Quando `mudouJanela` vira verdadeiro, ele faz, por frame:
//
//       serie.data()        -> cópia de 6.000 objetos (a doc diz que é cópia)
//       lista.map(paraCandle) -> 6.000 objetos novos
//       lista.map(paraVolume) -> 6.000 objetos novos
//       serie.setData(...)  x2
//
//   ~18.000 alocações por frame. Em regime normal `mudouJanela` é falso e só
//   o `update` roda — por isso a travada é intermitente e não aparece medindo
//   90 s parado (medido: 60 fps, p99 40 ms).
//
//   Ela aparece quando a janela fica em segundo plano: o WS continua entrando,
//   o `time` do candle muda, e ao voltar uma rajada de `setData` completos
//   acontece de uma vez.
//
// A REGRA
//   A série completa vai para o gráfico UMA vez (ou quando a janela realmente
//   troca de faixa). Depois disso, só `update` do último candle — barato e
//   constante, independente do tamanho da série.
import { describe, expect, it } from 'vitest'

import { decidirDesenho } from './useChart.partes'

const candle = (time: number, close = 100) => ({
  time, open: 100, high: 101, low: 99, close,
  midOpen: 100, midHigh: 101, midLow: 99, midClose: close,
  volume: 10, nTicks: 1,
})

describe('decidirDesenho', () => {
  it('primeira vez: setData (não há nada no gráfico)', () => {
    const d = decidirDesenho([candle(60), candle(120)], null)
    expect(d.modo).toBe('completo')
  })

  it('só o último candle mudou: update', () => {
    const d = decidirDesenho([candle(60), candle(120, 105)], [60, 120])
    expect(d.modo).toBe('atualiza')
  })

  it('candle novo empurrando a janela: update, NÃO setData', () => {
    // Este é o caso do dia a dia: a cada minuto entra um candle novo.
    // Reenviar 6.000 candles por causa de UM novo é o desperdício medido.
    const d = decidirDesenho(
      [candle(60), candle(120), candle(180)],
      [60, 120],
    )
    expect(d.modo).toBe('atualiza')
  })

  it('janela DESLOCADA (primeiro mudou): completo', () => {
    // O máximo de candles foi atingido e o mais antigo saiu: o gráfico tem de
    // refazer, senão o candle expulso fica desenhado para sempre.
    const d = decidirDesenho([candle(120), candle(180)], [60, 120])
    expect(d.modo).toBe('completo')
  })

  it('lista vazia: nada a fazer', () => {
    expect(decidirDesenho([], [60, 60]).modo).toBe('nada')
    expect(decidirDesenho([], null).modo).toBe('nada')
  })

  it('sem referência anterior mas com dados: completo', () => {
    expect(decidirDesenho([candle(60)], null).modo).toBe('completo')
  })

  it('o modo "atualiza" devolve SÓ o último candle (custo O(1))', () => {
    const lista = Array.from({ length: 6000 }, (_, i) => candle(60 * i))
    const d = decidirDesenho(lista, [0, 60 * 5998])
    expect(d.modo).toBe('atualiza')
    expect(d.ultimo!.time).toBe(60 * 5999)
  })
})
