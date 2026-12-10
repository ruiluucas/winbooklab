

import type { CandlestickData, HistogramData, UTCTimestamp } from 'lightweight-charts';
import type { Candle } from '../nucleo/candles';

const FUSO = 'America/Sao_Paulo';

const rotuloHora = (t: number): string =>
  new Date(t * 1000).toLocaleTimeString('pt-BR', {
    hour: '2-digit', minute: '2-digit', timeZone: FUSO,
  });

const rotuloDia = (t: number): string =>
  new Date(t * 1000).toLocaleDateString('pt-BR', {
    day: '2-digit', month: '2-digit', timeZone: FUSO,
  });

export const OPCOES = {
  layout: {
    background: { color: 'transparent' },
    textColor: '#8894ab',
    fontFamily: "'JetBrains Mono', monospace",
    fontSize: 11,
  },
  grid: {
    vertLines: { color: 'rgba(34,43,61,.55)' },
    horzLines: { color: 'rgba(34,43,61,.55)' },
  },
  rightPriceScale: { borderColor: '#222b3d', scaleMargins: { top: 0.08, bottom: 0.3 } },
  timeScale: {
    borderColor: '#222b3d',
    timeVisible: true,
    secondsVisible: true,

    tickMarkFormatter: (t: number, tipo: number) =>
      (tipo <= 2 ? rotuloDia(t) : rotuloHora(t)),
  },
  localization: {

    timeFormatter: (t: number) => {
      const d = new Date(t * 1000);
      return `${d.toLocaleDateString('pt-BR', { timeZone: FUSO })} ` +
             `${d.toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit', timeZone: FUSO })}`;
    },
  },
  crosshair: {
    mode: 0,
    vertLine: { color: '#4f8cff', width: 1, style: 2, labelBackgroundColor: '#4f8cff' },
    horzLine: { color: '#4f8cff', width: 1, style: 2, labelBackgroundColor: '#4f8cff' },
  },
} as const;

export const volume = (c: Candle): number | null => c.volume;
export const corVol = (c: Candle): string =>
  c.close >= c.open ? 'rgba(47,191,113,.45)' : 'rgba(229,72,77,.45)';

export const paraCandle = (c: Candle): CandlestickData => ({
  time: c.time as UTCTimestamp, open: c.open, high: c.high, low: c.low, close: c.close,
});

export function decidirDesenho(
  lista: readonly Candle[],
  anterior: readonly [number, number] | null,
): { modo: 'nada' | 'completo' | 'atualiza'; ultimo?: Candle } {
  if (!lista.length) return { modo: 'nada' };
  const ultimo = lista[lista.length - 1];
  if (!anterior) return { modo: 'completo' };
  const [primeiroAntes, ultimoAntes] = anterior;

  if (lista[0].time !== primeiroAntes) return { modo: 'completo' };

  if (ultimo.time >= ultimoAntes) return { modo: 'atualiza', ultimo };

  return { modo: 'completo' };
}

export const paraVolume = (c: Candle): HistogramData | null => {
  const v = volume(c);
  return v === null ? null : { time: c.time as UTCTimestamp, value: v, color: corVol(c) };
};
