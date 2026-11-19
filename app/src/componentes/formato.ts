/** lado 1 = ask, 2 = bid (convenção MT5). */
export type Lado = 1 | 2;

const finito = (n: unknown): boolean =>
  n !== undefined && n !== null && Number.isFinite(Number(n));

export const fmt = (n: unknown): string =>
  finito(n) ? Math.round(Number(n)).toLocaleString('pt-BR') : '—';

export const fmtP = (n: unknown): string =>
  finito(n) ? Number(n).toLocaleString('pt-BR', { minimumFractionDigits: 0 }) : '—';

/** "+12.345" quando positivo; o negativo já carrega o próprio sinal. */
export const fmtSinal = (n: unknown): string =>
  finito(n) ? ((Number(n) > 0 ? '+' : '') + fmt(n)) : '—';

/** Um nível do ladder: [lado, preço, volume]. lado 1 = ask, 2 = bid. */
export type Nivel = readonly [Lado, number, number];

export interface LadoSeparado {
  p: number;
  v: number;
}

/**
 * Separa o ladder em top N asks (pior→melhor, para desenhar) e bids
 * (melhor→pior). O que não é 1 nem 2 fica fora. `maxVol` é o maior volume
 * entre os níveis que serão desenhados — é a régua das barras.
 */
export function separarLadder(ladder: readonly Nivel[] | null | undefined, niveis = 5) {
  const asks: LadoSeparado[] = [];
  const bids: LadoSeparado[] = [];
  for (const [l, p, v] of ladder ?? []) {
    if (!Number.isFinite(p) || !Number.isFinite(v)) continue;
    if (l === 2) bids.push({ p, v });
    else if (l === 1) asks.push({ p, v });
  }
  asks.sort((a, b) => a.p - b.p); // melhor ask = menor preço
  bids.sort((a, b) => b.p - a.p); // melhor bid = maior preço
  const asksTop = asks.slice(0, niveis).reverse(); // pior em cima, melhor no mid
  const bidsTop = bids.slice(0, niveis);
  const maxVol = Math.max(1, ...asksTop.map((x) => x.v), ...bidsTop.map((x) => x.v));
  return { asks, bids, asksTop, bidsTop, maxVol };
}
