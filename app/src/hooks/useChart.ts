// useChart.ts — ciclo de vida do lightweight-charts, fora do React.
//
// O gráfico é imperativo (CONTRATO-UI §2): um `useEffect` cria o chart UMA vez
// e depois só chama `setData` / `update`. O React nunca re-renderiza durante o
// desenho — os candles vêm do agregador do núcleo, não de estado React.
import { useEffect, useRef } from 'react';
import {
  createChart, CandlestickSeries, HistogramSeries,
  type IChartApi, type ISeriesApi,
} from 'lightweight-charts';
import type { UTCTimestamp } from 'lightweight-charts';
import type { Candle } from '../nucleo/candles';
import { OPCOES, decidirDesenho, paraCandle, paraVolume } from './useChart.partes';

export interface ChartHandle {
  ref: React.RefObject<HTMLDivElement | null>;
  /** Recebe a série inteira do agregador e decide entre setData e update. */
  aplicar: (lista: readonly Candle[]) => void;
}

export function useChart(): ChartHandle {
  const ref = useRef<HTMLDivElement | null>(null);
  const api = useRef<IChartApi | null>(null);
  const velas = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const vol = useRef<ISeriesApi<'Histogram'> | null>(null);
  // Faixa [primeiro, último] JÁ DESENHADA, por valor.
  //
  //   Antes guardava a marca do último candle e decidia `mudouJanela` olhando
  //   `serie.data()` — que a doc descreve como CÓPIA, então era O(n) por frame
  //   só para decidir. Com 6.000 candles isso virava dezenas de milhares de
  //   alocações em rajada (travada ao voltar de segundo plano).
  //
  //   Agora a decisão sai dos números que já temos: `decidirDesenho`.
  const desenhado = useRef<[number, number] | null>(null);

  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const chart = createChart(el, { ...OPCOES });
    api.current = chart;
    velas.current = chart.addSeries(CandlestickSeries, {
      upColor: '#2fbf71', downColor: '#e5484d',
      borderUpColor: '#2fbf71', borderDownColor: '#e5484d',
      wickUpColor: '#2fbf71', wickDownColor: '#e5484d',
      priceFormat: { type: 'price', precision: 1, minMove: 0.5 },
    });
    vol.current = chart.addSeries(HistogramSeries, { priceFormat: { type: 'volume' }, priceScaleId: 'vol' });
    chart.priceScale('vol').applyOptions({ scaleMargins: { top: 0.78, bottom: 0 } });

    const redimensionar = () => {
      if (el.clientWidth > 0) chart.applyOptions({ width: el.clientWidth, height: el.clientHeight });
    };
    const ro = new ResizeObserver(redimensionar);
    ro.observe(el);
    const t = setTimeout(redimensionar, 60);

    return () => {
      clearTimeout(t);
      ro.disconnect();
      chart.remove();
      api.current = null;
      velas.current = null;
      vol.current = null;
      desenhado.current = null;
    };
  }, []);

  const aplicar = (lista: readonly Candle[]) => {
    const serie = velas.current;
    const v = vol.current;
    const chart = api.current;
    if (!serie || !v || !chart || !lista.length) return;

    // DECISÃO SEM `serie.data()` (05/12/2026) — ver `decidirDesenho`.
    //
    //   Antes: `serie.data()` a cada frame só para decidir se a janela mudou.
    //   A doc é explícita de que `data()` devolve CÓPIA; com até 6.000 candles
    //   isso era O(n) por frame, somado a dois `map` de 6.000. Quando a janela
    //   rolava em rajada (volta do segundo plano), travava.
    //
    //   Agora a decisão usa os números que já temos, e `data()` nunca roda.
    const ultimo = lista[lista.length - 1];
    const decisao = decidirDesenho(lista, desenhado.current);
    if (decisao.modo === 'nada') return;
    if (decisao.modo === 'atualiza') {
      const pontoVol = paraVolume(ultimo);
      serie.update(paraCandle(ultimo));
      v.update(pontoVol ?? { time: ultimo.time as UTCTimestamp });
      desenhado.current = [lista[0].time, ultimo.time];
      return;
    }

    {
      serie.setData(lista.map(paraCandle));
      // Volume: ponto ausente vira WHITESPACE (buraco explícito), não zero.
      // `null` do `paraVolume` significa "não sei", e zero desenharia uma
      // barra de altura zero indistinguível de "nenhum negócio".
      v.setData(lista.map((c) => paraVolume(c) ?? { time: c.time as UTCTimestamp }));
      // Ancorar no intervalo REAL dos dados: com o core fora do ar a lib ancora
      // em "agora" e os candles vão para a borda direita.
      try { chart.timeScale().setVisibleLogicalRange({ from: -1, to: lista.length + 1 }); } catch { /* versão sem a API */ }
      desenhado.current = [lista[0].time, ultimo.time];
    }
  };

  return { ref, aplicar };
}
