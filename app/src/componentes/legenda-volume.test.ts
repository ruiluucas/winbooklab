// A legenda de volume olha a série DESENHADA, não o histórico do banco.
//
// O DEFEITO (05/12/2026 — "fica mostrando vol: indisponível")
//
//   `PainelPreco` decidia a legenda assim:
//
//       const temVolume = passado.some((c) => c.volume !== null);
//
//   `passado` é o histórico que o core serve do BANCO, no formato
//   [t, o, h, l, c] — sem volume. Então `passado` era 100% `null` e a legenda
//   dizia "vol: indisponível" PARA SEMPRE, mesmo com:
//
//       - o core mandando 297 buckets de `volPorSegundo`
//       - o candle ao vivo valendo 27 contratos (medido no app real)
//
//   O volume que existe está em `candles` (histórico + ao vivo fundidos), que
//   é justamente o que o gráfico desenha. Olhar a fonte errada.
import { describe, expect, it } from 'vitest'

import { temVolumeDesenhavel } from './PainelPreco.partes'

const c = (volume: number | null) => ({ volume })

describe('temVolumeDesenhavel', () => {
  it('um candle ao vivo com volume já basta', () => {
    expect(temVolumeDesenhavel([c(null), c(null), c(27)])).toBe(true)
  })

  it('tudo null: sem volume (legenda avisa)', () => {
    expect(temVolumeDesenhavel([c(null), c(null)])).toBe(false)
  })

  it('série vazia: sem volume', () => {
    expect(temVolumeDesenhavel([])).toBe(false)
  })

  it('volume ZERO é volume conhecido, conta como presente', () => {
    // Zero afirma "nenhum negócio no balde". É informação, não ausência.
    expect(temVolumeDesenhavel([c(0)])).toBe(true)
  })

  it('não confunde null com 0 (a distinção existe e é o ponto)', () => {
    expect(temVolumeDesenhavel([c(null)])).toBe(false)
    expect(temVolumeDesenhavel([c(0)])).toBe(true)
  })
})
