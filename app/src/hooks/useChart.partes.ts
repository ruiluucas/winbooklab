/** Logica pura de atualizacao do grafico, sem dependencia de biblioteca.
 *
 * `decidirDesenho` diz se o proximo frame precisa redesenhar tudo ou so
 * atualizar o ultimo candle. Fica separado do canvas para poder ser testado
 * sem DOM.
 */

import type { Candle } from '../nucleo/candles'

export function decidirDesenho(
  lista: readonly Candle[],
  anterior: readonly [number, number] | null,
): { modo: 'nada' | 'completo' | 'atualiza'; ultimo?: Candle } {
  if (!lista.length) return { modo: 'nada' }
  const ultimo = lista[lista.length - 1]
  if (!anterior) return { modo: 'completo' }
  const [primeiroAntes, ultimoAntes] = anterior

  // Janela deslocada: o primeiro candle mudou, entao nao da para so atualizar.
  if (lista[0].time !== primeiroAntes) return { modo: 'completo' }

  if (ultimo.time >= ultimoAntes) return { modo: 'atualiza', ultimo }

  return { modo: 'completo' }
}

/** Volume negociado no candle. `null` = sem dado; nao confundir com 0. */
export const volume = (c: Candle): number | null => c.volume

/** Cor da barra de volume, seguindo a direcao do candle. */
export const corVol = (c: Candle): string =>
  c.close >= c.open ? 'rgba(47,191,113,.45)' : 'rgba(229,72,77,.45)'
