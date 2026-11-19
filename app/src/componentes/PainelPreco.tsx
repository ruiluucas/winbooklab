// PainelPreco.tsx — gráfico de candles a partir do mid que o core empurra.
//
// O React só reserva o <div>: quem desenha é o lightweight-charts, criado uma
// vez em `useChart`. A cadência é 500 ms (CONTRATO-UI §2) — a lib já faz o
// próprio update interno e um setState por mensagem é exatamente o que não fazer.
import { useEffect, useMemo } from 'react';
import { CabecalhoPainel, Info, Painel } from './Tooltip';
import { useChart } from '../hooks/useChart';
import { useMercado } from '../hooks/useMercado';
import { useGrafico, type Timeframe } from '../store/grafico';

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
  // Só troca de referência quando um candle novo aparece: o gráfico não precisa
  // do high/low do candle em andamento para decidir, e `update` é barato.
  const candles = useMercado('grafico', (s) => s.analise?.candles ?? []);

  useEffect(() => {
    if (ativo) chart.aplicar(candles);
  }, [ativo, candles, chart]);

  const rotuloTf = useMemo(
    () => TFS.find((t) => t.bucket === bucket)?.rotulo ?? '1 min',
    [bucket],
  );

  return (
    <Painel className="flex min-h-0 flex-col" data-testid="painel-preco">
      <CabecalhoPainel titulo={<>Preço <span className="ml-1 font-mono normal-case tracking-normal text-accent">{rotuloTf}</span></>}>
        <Info texto={DICA} />
        <div className="flex gap-0.5 rounded-md border border-panel-border bg-bg p-0.5">
          {TFS.map((t) => (
            <button
              key={t.bucket}
              type="button"
              onClick={() => trocar(t)}
              className={`rounded px-2 py-[3px] text-[10.5px] transition-colors ${
                t.bucket === bucket ? 'bg-panel2 text-panel-txt' : 'text-panel-dim hover:text-panel-txt'
              }`}
            >
              {t.rotulo}
            </button>
          ))}
        </div>
      </CabecalhoPainel>
      {/* Altura fixa por janela, não `flex-1`: o painel vive num grid de altura
          indefinida e `flex-1` faz a altura depender do conteúdo — que é o
          mesmo gráfico. Ver o comentário do Bookmap sobre a realimentação. */}
      <div ref={chart.ref} className="h-[clamp(240px,42vh,460px)] w-full" data-testid="grafico" />
    </Painel>
  );
}
