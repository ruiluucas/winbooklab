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
import type { Candle } from '../nucleo/candles';
import { OPCOES, paraCandle, paraVolume } from './useChart.partes';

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
  const ultima = useRef<readonly Candle[] | null>(null);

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
      ultima.current = null;
    };
  }, []);

  const aplicar = (lista: readonly Candle[]) => {
    const serie = velas.current;
    const v = vol.current;
    const chart = api.current;
    if (!serie || !v || !chart || !lista.length || ultima.current === lista) return;
    ultima.current = lista;

    const dados = serie.data();
    const primeira = lista[0];
    const ultimo = lista[lista.length - 1];
    // Mesma referência do agregador: se só o último candle mudou, `update` basta.
    const mudouJanela = dados.length === 0
      || dados[0].time !== primeira.time
      || dados[dados.length - 1].time !== ultimo.time;

    if (mudouJanela) {
      serie.setData(lista.map(paraCandle));
      v.setData(lista.map(paraVolume));
      // Ancorar no intervalo REAL dos dados: com o core fora do ar a lib ancora
      // em "agora" e os candles vão para a borda direita.
      try { chart.timeScale().setVisibleLogicalRange({ from: -1, to: lista.length + 1 }); } catch { /* versão sem a API */ }
      return;
    }
    serie.update(paraCandle(ultimo));
    v.update(paraVolume(ultimo));
  };

  return { ref, aplicar };
}
