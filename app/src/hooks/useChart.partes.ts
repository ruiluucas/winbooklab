// useChart.partes — opções do gráfico e a conversão candle → dado da lib.
//
// Puro: sem DOM, sem estado. Sair do hook deixa o `useChart` só com o ciclo de
// vida (criar uma vez, aplicar depois), que é a parte que importa ler.
import type { CandlestickData, HistogramData, UTCTimestamp } from 'lightweight-charts';
import type { Candle } from '../nucleo/candles';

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
  timeScale: { borderColor: '#222b3d', timeVisible: true, secondsVisible: true },
  crosshair: {
    mode: 0,
    vertLine: { color: '#4f8cff', width: 1, style: 2, labelBackgroundColor: '#4f8cff' },
    horzLine: { color: '#4f8cff', width: 1, style: 2, labelBackgroundColor: '#4f8cff' },
  },
} as const;

export const volume = (c: Candle): number => Math.max(1, Math.round(Math.abs(c.high - c.low) * 10 + 1));
export const corVol = (c: Candle): string =>
  c.close >= c.open ? 'rgba(47,191,113,.45)' : 'rgba(229,72,77,.45)';

export const paraCandle = (c: Candle): CandlestickData => ({
  time: c.time as UTCTimestamp, open: c.open, high: c.high, low: c.low, close: c.close,
});

export const paraVolume = (c: Candle): HistogramData => ({
  time: c.time as UTCTimestamp, value: volume(c), color: corVol(c),
});
