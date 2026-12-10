

import { useEffect, useMemo } from 'react';
import { CandlestickChart } from 'lucide-react';
import { CabecalhoPainel, Info, Painel } from './Tooltip';
import { temVolumeDesenhavel } from './PainelPreco.partes';
import { useChart } from '../hooks/useChart';
import { useMercadoComVersao } from '../hooks/useMercado';
import { useGrafico, type Timeframe } from '../store/grafico';
import type { MercadoState } from '../store/mercado';
import { useHistorico } from '../hooks/useHistorico';
import { enviar, registrarAck, useConexao } from '../store/conexao';
import { Tabs, TabsList, TabsTrigger } from './ui/tabs';

const selCandles = (s: MercadoState) => s.analise?.candles ?? [];

const TFS: readonly Timeframe[] = [
  { min: 10, bucket: 15, rotulo: '15s' },
  { min: 30, bucket: 60, rotulo: '1 min' },
  { min: 120, bucket: 300, rotulo: '5 min' },
];

const DICA = 'Candles montados no próprio app a partir do mid que o core empurra a cada 100 ms. '
  + 'Fuso em BRT. Barras embaixo = volume do candle.';

export function PainelPreco({ ativo }: { ativo: boolean }) {
  const chart = useChart();
  const bucket = useGrafico((s) => s.bucket);
  const trocar = useGrafico((s) => s.trocar);

  const { valor: aoVivoBruto, versao: versaoGrafico } =
    useMercadoComVersao('grafico', selCandles);
  const aoVivo = aoVivoBruto as typeof aoVivoBruto;

  const conectado = useConexao((s) => s.estado === 'conectado');
  const { candles: passado, estado: estadoHist, msg: msgHist } = useHistorico(
    enviar, registrarAck, conectado, ativo,
  );

  const candles = useMemo(() => {
    if (!passado.length) return aoVivo;

    const ultimoHist = passado[passado.length - 1].time;
    const novos = aoVivo.filter((c) => c.time >= ultimoHist);

    const base = passado.filter((c) => c.time < ultimoHist);
    return [...base, ...novos];
  }, [passado, aoVivo]);

  useEffect(() => {
    if (ativo || candles.length) chart.aplicar(candles);

  }, [ativo, candles, chart, versaoGrafico]);

  const rotuloTf = useMemo(
    () => TFS.find((t) => t.bucket === bucket)?.rotulo ?? '1 min',
    [bucket],
  );

  const temVolume = temVolumeDesenhavel(candles);

  return (
    <Painel className="flex min-h-0 flex-col" data-testid="painel-preco">
      <CabecalhoPainel icone={CandlestickChart} titulo={
        <>Preço <span className="ml-1 font-mono normal-case tracking-normal text-accent">{rotuloTf}</span></>
      }>
        {}
        <span
          data-testid="historico-status"
          title={msgHist}
          className={`font-mono text-[9.5px] ${
            estadoHist === 'ok' ? 'text-ok'
              : estadoHist === 'erro' ? 'text-bad'
                : estadoHist === 'carregando' ? 'text-accent' : 'text-panel-dim'
          }`}
        >
          {estadoHist === 'ok' ? `${passado.length} do banco`
            : estadoHist === 'carregando' ? 'lendo banco…'
              : estadoHist === 'erro' ? 'banco off'
                : estadoHist === 'vazio' ? 'sem histórico' : ''}
        </span>
        <Info texto={DICA} />
        {}
        <span
          data-testid="volume-legenda"
          title={temVolume
            ? 'Contratos negociados no candle, somados da agressão (volPorSegundo)'
            : 'O core não está mandando volPorSegundo: o histograma fica vazio. '
              + 'Mostrar amplitude de preço ali seria informação enganosa.'}
          className={`font-mono text-[9.5px] ${temVolume ? 'text-panel-dim' : 'text-warn'}`}
        >
          {temVolume ? 'vol: contratos' : 'vol: indisponível'}
        </span>
        {}
        <Tabs value={String(bucket)} onValueChange={(v) => {
          const alvo = TFS.find((x) => String(x.bucket) === v);
          if (alvo) trocar(alvo);
        }}>
          <TabsList aria-label="Timeframe do gráfico">
            {TFS.map((t) => (
              <TabsTrigger key={t.bucket} value={String(t.bucket)}>
                {t.rotulo}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </CabecalhoPainel>
      {}
      <div ref={chart.ref} className="h-[clamp(240px,42vh,460px)] w-full" data-testid="grafico" />
    </Painel>
  );
}
