import { useState } from 'react';
import { Info } from './Tooltip';
import { fmt, fmtP, separarLadder, type Nivel } from './formato';
import { Rows3 } from 'lucide-react';

export interface LivroOfertasProps {
  ladder: readonly Nivel[];
  mid?: number | null;
  /** Spread pré-calculado pelo store; se ausente, sai do ladder. */
  spread?: number | null;
  /** OBI pré-calculado; se ausente, sai da soma dos top N. */
  obi?: number | null;
  niveis?: number;
}

const TIP_BOOK =
  'Lado do livro vindo do core no push de 100 ms. Barras = volume do nível.\nOBI = (Vbid − Vask) / (Vbid + Vask); positivo = pressão de compra.';

/** Uma linha do ladder. A classe `bl` é o que o smoke procura. */
function Linha({ preco, volume, pct, lado }: { preco: number; volume: number; pct: number; lado: 'ask' | 'bid' }) {
  return (
    <div
      className="bl relative grid grid-cols-[1fr_auto] gap-2 overflow-hidden rounded-[4px] px-2 py-[3px]"
      title={`${lado === 'ask' ? 'venda' : 'compra'} ${fmtP(preco)} · vol ${fmt(volume)}`}
    >
      <span
        aria-hidden="true"
        className={`absolute inset-y-0 right-0 z-0 rounded-[3px] opacity-[.18] ${lado === 'ask' ? 'bg-ask' : 'bg-bid'}`}
        style={{ width: `${pct}%` }}
      />
      <span className="relative z-[1] font-mono text-right text-panel-dim">{fmt(volume)}</span>
      <span className={`relative z-[1] font-mono font-medium ${lado === 'ask' ? 'text-ask' : 'text-bid'}`}>
        {fmtP(preco)}
      </span>
    </div>
  );
}

const ColHead = () => (
  <div className="bl colhead block px-2 pb-0.5 pt-1 text-[9px] uppercase tracking-[.7px] text-panel-dim">
    <span>vol</span>
    <span className="float-right">preço</span>
  </div>
);

export function LivroOfertas({ ladder, mid, spread, obi, niveis = 5 }: LivroOfertasProps) {
  const [dica, setDica] = useState<string | null>(null);
  const { asks, bids, asksTop, bidsTop, maxVol } = separarLadder(ladder, niveis);

  const somaB = bidsTop.reduce((a, x) => a + x.v, 0);
  const somaA = asksTop.reduce((a, x) => a + x.v, 0);
  const obiMostra =
    typeof obi === 'number' && Number.isFinite(obi) ? obi : somaA + somaB > 0 ? (somaB - somaA) / (somaB + somaA) : 0;

  const bestAsk = asks.length ? asks[0].p : null;
  const bestBid = bids.length ? bids[0].p : null;
  const spreadMostra = spread !== undefined ? spread : bestAsk !== null && bestBid !== null ? bestAsk - bestBid : null;
  const pct = (v: number) => (maxVol > 0 ? Math.max(2, Math.round((v / maxVol) * 100)) : 0);

  return (
    <div className="flex flex-col" data-testid="livro-ofertas">
      <div className="mb-2.5 flex items-center gap-2">
        <h2 className="flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-[.7px] text-panel-dim">
          {/* Rows3: linhas empilhadas de preço — é o que o ladder é. */}
          <Rows3 className="h-3 w-3 flex-none opacity-80" strokeWidth={2} aria-hidden />
          Book
          <Info texto={TIP_BOOK} />
        </h2>
        <span
          className="ml-auto font-mono text-[11px] text-panel-dim"
          data-testid="book-spread"
          onMouseEnter={() => setDica('spread = melhor ask − melhor bid, em pontos')}
          onMouseLeave={() => setDica(null)}
        >
          {spreadMostra === null || !Number.isFinite(spreadMostra) ? '—' : `spread ${fmtP(spreadMostra)} pts`}
        </span>
      </div>

      <div className="flex flex-col gap-px font-mono text-[11.5px]">
        <ColHead />
        <div className="ladder asks flex flex-col gap-px" id="asks" aria-label={`vendas: ${asksTop.length} níveis`}>
          {asksTop.map((x) => (
            <Linha key={`a${x.p}`} lado="ask" preco={x.p} volume={x.v} pct={pct(x.v)} />
          ))}
        </div>

        <div className="my-1.5 flex items-center justify-between border-y border-panel-border px-2 py-2.5">
          <span id="book-mid" className="font-mono text-[17px] font-semibold tracking-[-.4px]" data-testid="book-mid">
            {mid === null || mid === undefined || !Number.isFinite(mid) ? '—' : fmtP(mid)}
          </span>
          <span className="flex items-center gap-1.5">
            <span className="text-[9px] uppercase tracking-[.6px] text-panel-dim">OBI</span>
            <span
              id="book-obi"
              className={`font-mono text-[12px] font-semibold ${obiMostra >= 0 ? 'text-bid' : 'text-ask'}`}
              data-testid="book-obi"
            >
              {(obiMostra >= 0 ? '+' : '') + obiMostra.toFixed(3)}
            </span>
          </span>
        </div>

        <div className="ladder bids flex flex-col gap-px" id="bids" aria-label={`compras: ${bidsTop.length} níveis`}>
          {bidsTop.map((x) => (
            <Linha key={`b${x.p}`} lado="bid" preco={x.p} volume={x.v} pct={pct(x.v)} />
          ))}
        </div>
        <ColHead />
      </div>
      {dica && <span className="sr-only">{dica}</span>}
    </div>
  );
}
