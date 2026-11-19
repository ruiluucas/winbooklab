import type { ReactNode } from 'react';
import { Info } from './Tooltip';
import { fmt, fmtP, fmtSinal } from './formato';

export interface PosicaoVista {
  entrada: number;
  direcao: number; // > 0 compra, < 0 venda
  alvoPreco?: number | null;
  stopPreco?: number | null;
}

export interface StatsVista {
  n: number;
  total: number;
  mediana?: number;
  acerto: number;
}

export interface MetricasProps {
  posicao: PosicaoVista | null;
  pernadas?: number | null;
  alvo?: number | null;
  stop?: number | null;
  stats: StatsVista;
}

function Tile({ rotulo, info, children }: { rotulo: string; info: string; children: ReactNode }) {
  return (
    <div className="metric flex flex-col gap-1 bg-panel px-3.5 py-[11px]">
      <span className="flex items-center text-[9px] uppercase tracking-[.6px] text-panel-dim">
        {rotulo}
        <Info texto={info} />
      </span>
      {children}
    </div>
  );
}

const valor = 'font-mono text-[16px] font-semibold tracking-[-.5px]';

/** 6 tiles da estratégia. Só o `total` muda de cor, e só quando há trade. */
export function Metricas({ posicao, pernadas, alvo, stop, stats }: MetricasProps) {
  const pos = posicao;
  const corPos = pos ? (pos.direcao > 0 ? 'text-bid' : 'text-ask') : 'text-panel-dim';
  const corTotal = stats.n ? (stats.total >= 0 ? 'text-ok' : 'text-bad') : 'text-panel-txt';

  return (
    <section className="metrics grid grid-cols-[repeat(auto-fit,minmax(145px,1fr))] gap-px overflow-hidden rounded-[10px] border border-panel-border bg-panel-border">
      <Tile rotulo="posição" info="Posição aberta agora, segundo o core. Vazio = fora do mercado.">
        <span className={`${valor} text-[13px] ${corPos}`} data-testid="m-posicao">
          {pos ? `${pos.direcao > 0 ? 'COMPRA' : 'VENDA'} @ ${fmt(pos.entrada)}` : 'fora'}
        </span>
      </Tile>
      <Tile rotulo="pernadas" info="Quantidade de pernadas configuradas no core.">
        <span className={valor} data-testid="m-pernadas">
          {fmt(pernadas)}
        </span>
      </Tile>
      <Tile rotulo="alvo / stop" info="Alvo e stop em pontos, como o core está usando.">
        <span className={`${valor} text-[13px]`} data-testid="m-alvo">
          {fmt(alvo)} / {fmt(stop)}
        </span>
      </Tile>
      <Tile rotulo="trades" info="Trades fechados na sessão do core.">
        <span className={valor} data-testid="m-trades">
          {fmt(stats.n)}
        </span>
      </Tile>
      <Tile rotulo="total (pts)" info="Soma do P&L em pontos. Verde = positivo.">
        <span className={`${valor} ${corTotal}`} data-testid="m-total">
          {fmtSinal(stats.total)}
        </span>
      </Tile>
      <Tile rotulo="acerto" info="Percentual de trades com P&L positivo.">
        <span className={valor} data-testid="m-acerto">
          {stats.n ? `${stats.acerto.toFixed(1)}%` : '—'}
        </span>
      </Tile>
      <span className="sr-only">
        {pos && pos.alvoPreco != null ? `alvo em ${fmtP(pos.alvoPreco)}` : ''}
        {pos && pos.stopPreco != null ? ` stop em ${fmtP(pos.stopPreco)}` : ''}
      </span>
    </section>
  );
}
