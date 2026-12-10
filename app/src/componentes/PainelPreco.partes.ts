

import type { Candle } from '../nucleo/candles';

export function temVolumeDesenhavel(
  lista: readonly Pick<Candle, 'volume'>[],
): boolean {
  return lista.some((c) => c.volume !== null && c.volume !== undefined);
}
