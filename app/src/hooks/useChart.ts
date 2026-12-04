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
  // Guarda a MARCA (string) do último candle desenhado, não a referência:
  // o agregador devolve o mesmo array mutável, e comparar referência sempre dava igual.
  const ultima = useRef<string | null>(null);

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
    if (!serie || !v || !chart || !lista.length) return;

    // GUARDA POR CONTEÚDO, NÃO SÓ POR REFERÊNCIA.
    // `ultima.current === lista` só comparava o array: quando o `useMemo` do
    // painel devolvia a MESMA referência (passado e ao vivo inalterados), o
    // `aplicar` saía cedo mesmo com o ÚLTIMO candle diferente — que é o caso do
    // candle em andamento, cujo preço muda sem o `time` mudar. O gráfico ficava
    // parado. Agora compara também o fechamento e o extremo do último candle.
    const ultimo = lista[lista.length - 1];

    // GUARDA POR VALOR, NÃO POR REFERÊNCIA DE OBJETO.
    // A tentativa anterior guardava `ultima.current = lista` e comparava
    // `anterior[last]` com `ultimo` — mas o agregador devolve o MESMO array
    // mutável, então `anterior[last]` e `ultimo` eram literalmente o mesmo
    // objeto e a comparação dava sempre igual: o `aplicar` saía cedo em ~97%
    // das chamadas (medido: saiu 73 de 75). O gráfico congelava no candle de
    // abertura. Aqui guardo os NÚMEROS do último candle desenhado.
    const marca = `${ultimo.time}|${ultimo.open}|${ultimo.high}|${ultimo.low}|${ultimo.close}`;
    if (ultima.current === marca) return;
    ultima.current = marca;

    const dados = serie.data();
    const primeira = lista[0];
    // Mesma referência do agregador: se só o último candle mudou, `update` basta.
    const mudouJanela = dados.length === 0
      || dados[0].time !== primeira.time
      || dados[dados.length - 1].time !== ultimo.time;

    if (mudouJanela) {
      serie.setData(lista.map(paraCandle));
      // Volume: ponto ausente vira WHITESPACE (buraco explícito), não zero.
      // `null` do `paraVolume` significa "não sei", e zero desenharia uma
      // barra de altura zero indistinguível de "nenhum negócio".
      v.setData(lista.map((c) => paraVolume(c) ?? { time: c.time as UTCTimestamp }));
      // Ancorar no intervalo REAL dos dados: com o core fora do ar a lib ancora
      // em "agora" e os candles vão para a borda direita.
      try { chart.timeScale().setVisibleLogicalRange({ from: -1, to: lista.length + 1 }); } catch { /* versão sem a API */ }
      return;
    }
    serie.update(paraCandle(ultimo));
    const pontoVol = paraVolume(ultimo);
    v.update(pontoVol ?? { time: ultimo.time as UTCTimestamp });
  };

  return { ref, aplicar };
}
