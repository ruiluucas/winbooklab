import type { Candle } from '../nucleo/candles'

export function decidirDesenho(
  lista: readonly Candle[],
  anterior: readonly [number, number] | null,
): { modo: 'nada' | 'completo' | 'atualiza'; ultimo?: Candle } {
  if (!lista.length) return { modo: 'nada' }
  const ultimo = lista[lista.length - 1]
  if (!anterior) return { modo: 'completo' }
  const [primeiroAntes, ultimoAntes] = anterior

  if (lista[0].time !== primeiroAntes) return { modo: 'completo' }

  if (ultimo.time >= ultimoAntes) return { modo: 'atualiza', ultimo }

  return { modo: 'completo' }
}

export const volume = (c: Candle): number | null => c.volume

export const corVol = (c: Candle): string =>
  c.close >= c.open ? 'rgba(47,191,113,.45)' : 'rgba(229,72,77,.45)'
