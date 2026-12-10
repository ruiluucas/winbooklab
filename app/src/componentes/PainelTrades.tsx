import { Info } from './Tooltip';
import { fmt, fmtSinal } from './formato';
import { ScrollArea } from './ui/scroll-area';
import { Receipt } from 'lucide-react';
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from './ui/table';

export interface TradeVista {
  entrada: number;
  saida: number;
  pnl: number;
  motivo?: string | null;
  dur?: number | null;
}

export interface PainelTradesProps {
  trades: readonly TradeVista[];

  n?: number;
  mediana?: number;
  sigma?: number | null;

  limite?: number;
}

const DICA =
  'Trades fechados na sessão do core, o mais recente em cima.\nMais novo primeiro · duração em segundos';

export function PainelTrades({ trades, n, mediana, sigma, limite = 12 }: PainelTradesProps) {
  const lista = trades.slice(-limite).reverse();
  const total = n ?? trades.length;

  const status = lista.length
    ? `${total} trades · mediana ${fmt(mediana)} pts · σ ${sigma == null ? '—' : sigma}`
    : '—';

  return (
    <section className="panel min-w-0 rounded-[10px] border border-panel-border bg-panel p-3.5">
      <div className="mb-2.5 flex items-center gap-2">
        <h2 className="flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-[.7px] text-panel-dim">
          {}
          <Receipt className="h-3 w-3 flex-none opacity-80" strokeWidth={2} aria-hidden />
          Últimos trades
          <Info texto={DICA} />
        </h2>
        <span className="ml-auto font-mono text-[10px] text-panel-dim" data-testid="trades-status">
          {status}
        </span>
      </div>

      {lista.length ? (
        <ScrollArea className="max-h-[300px] rounded-[7px] border border-panel-border bg-bg">
          <Table data-testid="trades-out" className="font-mono">
            <TableHeader>
              <TableRow className="hover:bg-transparent">
                <TableHead className="text-right">entrada</TableHead>
                <TableHead className="text-right">saída</TableHead>
                <TableHead className="text-right">pnl</TableHead>
                <TableHead>motivo</TableHead>
                <TableHead className="text-right">dur</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {lista.map((t, i) => {
                const positivo = t.pnl > 0;
                return (
                  <TableRow key={`${t.entrada}-${t.saida}-${i}`}>
                    <TableCell className="text-right tabular-nums text-[#b8c4d9]">{fmt(t.entrada)}</TableCell>
                    <TableCell className="text-right tabular-nums text-[#b8c4d9]">{fmt(t.saida)}</TableCell>
                    <TableCell
                      className={`text-right tabular-nums font-semibold ${
                        t.pnl === 0 ? 'text-panel-dim' : positivo ? 'text-ok' : 'text-bad'
                      }`}
                    >
                      {fmtSinal(t.pnl)}
                    </TableCell>
                    <TableCell className="text-[#8b97ad]">{t.motivo || '—'}</TableCell>
                    <TableCell className="text-right tabular-nums text-[#8b97ad]">
                      {t.dur == null ? '—' : `${t.dur} s`}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </ScrollArea>
      ) : (
        <div
          data-testid="trades-out"
          className="flex min-h-[54px] items-center justify-center rounded-[7px] border border-panel-border bg-bg p-3 font-mono text-[11.5px] text-[#b8c4d9]"
        >
          — sem trades —
        </div>
      )}
    </section>
  );
}
