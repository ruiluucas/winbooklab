
export type Lado = 1 | 2;

const finito = (n: unknown): boolean =>
  n !== undefined && n !== null && Number.isFinite(Number(n));

export const fmt = (n: unknown): string =>
  finito(n) ? Math.round(Number(n)).toLocaleString('pt-BR') : '—';

export const fmtP = (n: unknown): string =>
  finito(n) ? Number(n).toLocaleString('pt-BR', { minimumFractionDigits: 0 }) : '—';

export const fmtSinal = (n: unknown): string =>
  finito(n) ? ((Number(n) > 0 ? '+' : '') + fmt(n)) : '—';

export type Nivel = readonly [Lado, number, number];

export interface LadoSeparado {
  p: number;
  v: number;
}

export function separarLadder(ladder: readonly Nivel[] | null | undefined, niveis = 5) {
  const asks: LadoSeparado[] = [];
  const bids: LadoSeparado[] = [];
  for (const [l, p, v] of ladder ?? []) {
    if (!Number.isFinite(p) || !Number.isFinite(v)) continue;
    if (l === 2) bids.push({ p, v });
    else if (l === 1) asks.push({ p, v });
  }
  asks.sort((a, b) => a.p - b.p);
  bids.sort((a, b) => b.p - a.p);
  const asksTop = asks.slice(0, niveis).reverse();
  const bidsTop = bids.slice(0, niveis);
  const maxVol = Math.max(1, ...asksTop.map((x) => x.v), ...bidsTop.map((x) => x.v));
  return { asks, bids, asksTop, bidsTop, maxVol };
}
