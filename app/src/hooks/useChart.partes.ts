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

/**
 * Volume NEGOCIADO do candle, em contratos. `null` = não sei.
 *
 * ERA (até 04/12/2026 — P0 da auditoria):
 *     Math.max(1, Math.round(Math.abs(c.high - c.low) * 10 + 1))
 *
 *   Isso é AMPLITUDE DE PREÇO, não volume. Um candle de 5 pts de variação
 *   mostrava "51 contratos"; um de 50 pts, "501". E o `.max(1, ...)`
 *   garantia barra em todo candle — inclusive nos que não tiveram negócio
 *   nenhum, escondendo a ausência de dado.
 *
 *   Numa tela de tape reading, histograma de volume é leitura de
 *   PARTICIPAÇÃO. Mostrar amplitude ali é pior que não mostrar nada.
 *
 * Agora vem de `c.volume`, somado do `volPorSegundo` do contrato. Quando o
 * core não manda o dado, `null` — e o histograma fica vazio, com o painel
 * dizendo "volume indisponível" em vez de inventar número.
 */
export const volume = (c: Candle): number | null => c.volume;
export const corVol = (c: Candle): string =>
  c.close >= c.open ? 'rgba(47,191,113,.45)' : 'rgba(229,72,77,.45)';

export const paraCandle = (c: Candle): CandlestickData => ({
  time: c.time as UTCTimestamp, open: c.open, high: c.high, low: c.low, close: c.close,
});

/**
 * Decide COMO desenhar — a parte cara, isolada para ser testável sem canvas.
 *
 * O DEFEITO (05/12/2026 — "o gráfico às vezes dá uma travada")
 *   O agregador guarda até 6.000 candles (`AgregadorCandles(60, 6000)`) e a
 *   `aplicar` roda a cada push do WebSocket. Sempre que o `time` do último
 *   candle mudava, ela mandava a série INTEIRA de novo:
 *
 *       serie.data()          -> cópia de 6.000 objetos (a doc é explícita)
 *       lista.map(paraCandle) -> 6.000 objetos novos
 *       lista.map(paraVolume) -> 6.000 objetos novos
 *       setData() x2
 *
 *   ~18 mil alocações POR FRAME. Em regime parado isso não dispara (só o
 *   `update` roda) — daí a travada ser intermitente e não aparecer medindo
 *   90 s com a janela visível (medido: 60 fps, p99 40 ms). Aparece quando a
 *   janela fica em segundo plano e o WS continua entrando: ao voltar, a
 *   rajada de `setData` completos acontece toda de uma vez.
 *
 * A REGRA
 *   `completo`  -> só quando o gráfico está vazio ou quando o candle MAIS
 *                  ANTIGO mudou (a janela rolou e o expulso precisa sumir).
 *   `atualiza`  -> candle novo no fim OU último candle mudando. Custo O(1):
 *                  manda um objeto, não seis mil.
 *
 *   `anterior` = [time do primeiro, time do último] já desenhados, ou `null`.
 */
export function decidirDesenho(
  lista: readonly Candle[],
  anterior: readonly [number, number] | null,
): { modo: 'nada' | 'completo' | 'atualiza'; ultimo?: Candle } {
  if (!lista.length) return { modo: 'nada' };
  const ultimo = lista[lista.length - 1];
  if (!anterior) return { modo: 'completo' };
  const [primeiroAntes, ultimoAntes] = anterior;
  // O candle mais antigo saiu da janela: o gráfico ainda o tem desenhado.
  if (lista[0].time !== primeiroAntes) return { modo: 'completo' };
  // Candle novo OU o último mudando de preço — os dois cabem em `update`.
  if (ultimo.time >= ultimoAntes) return { modo: 'atualiza', ultimo };
  // Regressão temporal (histórico recarregado com menos candles): refaz.
  return { modo: 'completo' };
}

/**
 * Ponto da série de volume, ou `null` quando não há dado.
 *
 * A série do lightweight-charts não aceita `value: null` — o ponto tem de
 * ser OMITIDO. Devolver `null` aqui e filtrar no chamador é mais honesto
 * que colocar 0, que desenharia uma barra vazia indistinguível de "sem
 * negócio".
 */
export const paraVolume = (c: Candle): HistogramData | null => {
  const v = volume(c);
  return v === null ? null : { time: c.time as UTCTimestamp, value: v, color: corVol(c) };
};
