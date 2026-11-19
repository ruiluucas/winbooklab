import { Info } from './Tooltip';
import { fmt, fmtSinal } from './formato';

export interface TradeVista {
  entrada: number;
  saida: number;
  pnl: number;
  motivo?: string | null;
  dur?: number | null;
}

export interface PainelTradesProps {
  trades: readonly TradeVista[];
  /** `stats` do push: n, mediana, acerto. Usado só na linha de status. */
  n?: number;
  mediana?: number;
  sigma?: number | null;
  /** Quantos trades caber na lista (o original mostrava 12). */
  limite?: number;
}

const DICA =
  'Trades fechados na sessão do core, o mais recente em cima.\nMais novo primeiro · duração em segundos';

/** <pre> mono com o extrato curto. Manteve o formato de colunas do vanilla. */
export function PainelTrades({ trades, n, mediana, sigma, limite = 12 }: PainelTradesProps) {
  const lista = trades.slice(-limite).reverse();
  const total = n ?? trades.length;

  const cab = 'entrada   saida     pnl    motivo   dur';
  const corpo = lista
    .map((t) =>
      [
        String(fmt(t.entrada)).padStart(7),
        String(fmt(t.saida)).padStart(7),
        fmtSinal(t.pnl).padStart(7),
        String(t.motivo || '—').padEnd(8),
        t.dur == null ? '—' : `${t.dur} s`,
      ].join(' '),
    )
    .join('\n');

  const status = lista.length
    ? `${total} trades · mediana ${fmt(mediana)} pts · σ ${sigma == null ? '—' : sigma}`
    : '—';

  return (
    <section className="panel min-w-0 rounded-[10px] border border-panel-border bg-panel p-3.5">
      <div className="mb-2.5 flex items-center gap-2">
        <h2 className="flex items-center text-[11px] font-semibold uppercase tracking-[.8px] text-panel-dim">
          Últimos trades
          <Info texto={DICA} />
        </h2>
        <span className="ml-auto font-mono text-[10px] text-panel-dim" data-testid="trades-status">
          {status}
        </span>
      </div>
      <pre
        className="max-h-[300px] min-h-[54px] overflow-auto whitespace-pre rounded-[7px] border border-panel-border bg-bg p-3 font-mono text-[11.5px] leading-[1.55] text-[#b8c4d9]"
        data-testid="trades-out"
      >
        {lista.length ? `${cab}\n${corpo}` : '— sem trades —'}
      </pre>
    </section>
  );
}
