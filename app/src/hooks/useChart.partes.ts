// useChart.partes — opções do gráfico e a conversão candle → dado da lib.
//
// Puro: sem DOM, sem estado. Sair do hook deixa o `useChart` só com o ciclo de
// vida (criar uma vez, aplicar depois), que é a parte que importa ler.
import type { CandlestickData, HistogramData, UTCTimestamp } from 'lightweight-charts';
import type { Candle } from '../nucleo/candles';

// FUSO DO GRAFICO (o bug do "horario errado")
//   O lightweight-charts nao tem fuso: ele formata o epoch como se fosse UTC.
//   O WIN opera em BRT (UTC-3), entao 10:17 da manha virava 13:17 na tela —
//   3 horas adiantado, dia ainda certo (por isso o sintoma parecia bobo).
//
//   Duas saidas possiveis:
//     (a) deslocar o `time` dos dados em -3h  -> erra no horario de verao e
//         contamina todo dado que sair do grafico (marca d'agua, tooltip).
//     (b) formatar o eixo com a nossa regra -> o dado continua epoch correto e
//         so a RENDERIZACAO do rotulo muda. E o que fazemos.
//
//   `timeVisible` ja estava ligado; faltava o formatador. Sem ele a lib usa o
//   padrao dela, que e UTC.
const FUSO = 'America/Sao_Paulo';

/** Epoch (s) -> "HH:MM" em BRT, para o eixo de tempo. */
const rotuloHora = (t: number): string =>
  new Date(t * 1000).toLocaleTimeString('pt-BR', {
    hour: '2-digit', minute: '2-digit', timeZone: FUSO,
  });

/** Epoch (s) -> "DD/MM" em BRT, para a marca de virada de dia. */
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
    // O eixo passa a falar BRT. `tickMarkType` 0 = ano, 1 = mes, 2 = dia,
    // 3 = hora, 4 = minuto. Em 1 min de balde o rotulo util e a hora.
    tickMarkFormatter: (t: number, tipo: number) =>
      (tipo <= 2 ? rotuloDia(t) : rotuloHora(t)),
  },
  localization: {
    // Vale para o rotulo do crosshair e para o eixo, o que o lib consultar.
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

export const volume = (c: Candle): number => Math.max(1, Math.round(Math.abs(c.high - c.low) * 10 + 1));
export const corVol = (c: Candle): string =>
  c.close >= c.open ? 'rgba(47,191,113,.45)' : 'rgba(229,72,77,.45)';

export const paraCandle = (c: Candle): CandlestickData => ({
  time: c.time as UTCTimestamp, open: c.open, high: c.high, low: c.low, close: c.close,
});

export const paraVolume = (c: Candle): HistogramData => ({
  time: c.time as UTCTimestamp, value: volume(c), color: corVol(c),
});
