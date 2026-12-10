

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

  aplicar: (lista: readonly Candle[]) => void;
}

export function useChart(): ChartHandle {
  const ref = useRef<HTMLDivElement | null>(null);
  const api = useRef<IChartApi | null>(null);
  const velas = useRef<ISeriesApi<'Candlestick'> | null>(null);
  const vol = useRef<ISeriesApi<'Histogram'> | null>(null);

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

      v.setData(lista.map((c) => paraVolume(c) ?? { time: c.time as UTCTimestamp }));

      try { chart.timeScale().setVisibleLogicalRange({ from: -1, to: lista.length + 1 }); } catch {  }
      desenhado.current = [lista[0].time, ultimo.time];
    }
  };

  return { ref, aplicar };
}
