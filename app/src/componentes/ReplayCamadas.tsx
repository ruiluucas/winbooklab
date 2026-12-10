
import { useEffect, useRef, useState } from 'react';
import type { TradeA9 } from './Replay.tipos';
import { mL, mR, mT, geometria } from './Bookmap.geometria';

interface BlocoInfo {
  inicio: string;
  fim: string;
  precoMin: number;
  precoMax: number;
}

function useTamanho() {
  const ref = useRef<HTMLDivElement>(null);
  const [tam, setTam] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const medir = () => setTam({ w: el.clientWidth, h: el.clientHeight });
    medir();
    const ro = new ResizeObserver(medir);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return { ref, tam };
}

const ts = (iso: string) => new Date(iso).getTime() / 1000;

export function Camadas({
  refDia, trades, bloco, faixa: faixaVisivel, perfilDev, mostrarDev, mostrarRef,
}: {
  refDia: { poc: number; hvn: number[]; lvn: number[] } | null;
  trades: TradeA9[];
  bloco: BlocoInfo | null;

  faixa?: { tIni: number; tFim: number; pMin: number; pMax: number } | null;

  perfilDev?: { ts: number; poc: number; hvn: number[]; lvn: number[] }[];
  mostrarDev?: boolean;
  mostrarRef?: boolean;
}) {
  const { ref, tam } = useTamanho();
  const { w, h } = tam;

  const geo = geometria(w, h);
  const xEsq = mL;
  const xDir = Math.max(mL + 1, w - mR);
  const larguraPlot = xDir - xEsq;
  const yTopo = mT;
  const alturaPlot = Math.max(1, geo.gh);

  const t0 = faixaVisivel?.tIni ?? (bloco ? ts(bloco.inicio) : 0);
  const t1 = faixaVisivel?.tFim ?? (bloco ? ts(bloco.fim) : 1);
  const dur = Math.max(1e-6, t1 - t0);
  const pMin = faixaVisivel?.pMin ?? bloco?.precoMin ?? 0;
  const pMax = faixaVisivel?.pMax ?? bloco?.precoMax ?? 1;
  const amplitude = Math.max(1e-6, pMax - pMin);

  const X = (t: number) => xEsq + ((t - t0) / dur) * larguraPlot;
  const Y = (p: number) => yTopo + ((pMax - p) / amplitude) * alturaPlot;

  return (
    <div ref={ref} className="pointer-events-none absolute inset-0">
      {w > 0 && bloco && (
        <svg width={w} height={h} className="absolute inset-0" aria-hidden>
          {}
          {mostrarDev && (perfilDev?.length ?? 0) > 1 && (() => {
            const vis = (perfilDev ?? []).filter((p) => p.ts >= t0 && p.ts <= t1);
            if (vis.length < 2) return null;
            const segs: { x1: number; x2: number; p: number; cor: string; dash?: string }[] = [];
            for (let i = 0; i < vis.length - 1; i++) {
              const a = vis[i];
              const b = vis[i + 1];
              const x1 = X(a.ts);
              const x2 = X(b.ts);
              if (a.poc >= pMin && a.poc <= pMax)
                segs.push({ x1, x2, p: a.poc, cor: '#38bdf8' });

              for (const hv of a.hvn.slice(0, 4))
                if (hv >= pMin && hv <= pMax)
                  segs.push({ x1, x2, p: hv, cor: '#fbbf24', dash: '3 4' });
              for (const lv of a.lvn.slice(0, 4))
                if (lv >= pMin && lv <= pMax)
                  segs.push({ x1, x2, p: lv, cor: '#64748b', dash: '1 5' });
            }
            return (
              <g>
                {segs.map((s, i) => (
                  <line key={`d${i}`} x1={s.x1} x2={s.x2} y1={Y(s.p)} y2={Y(s.p)}
                        stroke={s.cor} strokeWidth={s.dash ? 0.9 : 1.6}
                        strokeDasharray={s.dash} strokeOpacity={s.dash ? 0.55 : 0.85} />
                ))}
                {}
                {(() => {
                  const ult = vis[vis.length - 1];
                  if (ult.poc < pMin || ult.poc > pMax) return null;
                  return (
                    <g>
                      <circle cx={X(ult.ts)} cy={Y(ult.poc)} r={3.2}
                              fill="#0d1117" stroke="#38bdf8" strokeWidth={2} />
                      <text x={Math.min(X(ult.ts) + 6, w - 60)} y={Y(ult.poc) - 5}
                            fill="#38bdf8" fontSize={10}
                            fontFamily="ui-monospace, monospace" fontWeight={700}
                            stroke="#0d1117" strokeWidth={3} paintOrder="stroke">
                        POC {ult.poc.toFixed(0)}
                      </text>
                    </g>
                  );
                })()}
              </g>
            );
          })()}

          {}
          {mostrarRef && refDia?.poc != null && refDia.poc >= pMin && refDia.poc <= pMax && (
            <line x1={xEsq} x2={xDir} y1={Y(refDia.poc)} y2={Y(refDia.poc)}
                  stroke="#38bdf8" strokeWidth={1} strokeOpacity={0.30} strokeDasharray="8 6" />
          )}
          {mostrarRef && refDia?.hvn.map((hv) =>
            hv >= pMin && hv <= pMax ? (
              <line key={`h${hv}`} x1={xEsq} x2={xDir} y1={Y(hv)} y2={Y(hv)}
                    stroke="#fbbf24" strokeWidth={0.8} strokeDasharray="4 4"
                    strokeOpacity={0.25} />
            ) : null,
          )}
          {mostrarRef && refDia?.lvn.map((lv) =>
            lv >= pMin && lv <= pMax ? (
              <line key={`l${lv}`} x1={xEsq} x2={xDir} y1={Y(lv)} y2={Y(lv)}
                    stroke="#64748b" strokeWidth={0.6} strokeDasharray="2 5"
                    strokeOpacity={0.25} />
            ) : null,
          )}

          {}
          {trades

            .filter((t) => ts(t.ts_saida) >= t0 && ts(t.ts_entrada) <= t1)
            .map((t) => {
            const ok = t.pontos_liquidos > 0;
            const cor = ok ? '#10b981' : '#ef4444';
            const xe = X(ts(t.ts_entrada));
            const xs = X(ts(t.ts_saida));
            const ye = Y(t.entrada);
            const ys = Y(t.saida);

            const risco = t.risco_pts || 0;
            const stop = t.entrada - t.direcao * risco;
            const alvo = t.entrada + t.direcao * risco;
            const noRange = (p: number) => p >= pMin && p <= pMax;

            const larg = Math.max(12, Math.abs(xs - xe));
            const x0 = Math.min(xe, xs);
            const y0 = Math.min(ye, ys);

            const alt = Math.max(10, Math.abs(ys - ye));

            return (
              <g key={`${t.sessao_id}-${t.ordem_na_sessao}`}>
                {}
                <rect x={x0} y={y0} width={larg} height={alt}
                      fill={cor} fillOpacity={0.45}
                      stroke={cor} strokeOpacity={1} strokeWidth={1.8} />

                {}
                <line x1={xe} x2={Math.max(xs, xe + 12)} y1={ye} y2={ye}
                      stroke="#ffffff" strokeWidth={1.6} strokeOpacity={0.95} />

                {}
                <line x1={xe} x2={Math.max(xs, xe + 12)} y1={ys} y2={ys}
                      stroke={cor} strokeWidth={2.2} strokeOpacity={1}
                      strokeDasharray="4 2" />

                {}
                <path
                  d={t.direcao > 0
                    ? `M ${xe} ${ye - 4} l 14 0 l -7 13 z`
                    : `M ${xe} ${ye + 4} l 14 0 l -7 -13 z`}
                  fill={cor} stroke="#0d1117" strokeWidth={0.8}
                />

                {}
                <circle cx={xs} cy={ys} r={6}
                        fill="#0d1117" stroke={cor} strokeWidth={2.2} />

                {}
                {risco > 0 && noRange(stop) && (
                  <line x1={xe} x2={Math.max(xs, xe + 20)} y1={Y(stop)} y2={Y(stop)}
                        stroke="#ef4444" strokeWidth={1.5} strokeDasharray="3 3"
                        strokeOpacity={0.9} />
                )}
                {risco > 0 && noRange(alvo) && (
                  <line x1={xe} x2={Math.max(xs, xe + 20)} y1={Y(alvo)} y2={Y(alvo)}
                        stroke="#10b981" strokeWidth={1.5} strokeDasharray="3 3"
                        strokeOpacity={0.9} />
                )}

                {}
                <text x={xe + 16} y={ye + 5} fill={cor} fontSize={13}
                      fontFamily="ui-monospace, monospace" fontWeight={700}
                      stroke="#0d1117" strokeWidth={3} paintOrder="stroke">
                  #{t.ordem_na_sessao}
                </text>
                <text x={xe + 16} y={ye + 22} fill={cor} fontSize={12}
                      fontFamily="ui-monospace, monospace" fontWeight={700}
                      stroke="#0d1117" strokeWidth={3} paintOrder="stroke">
                  {t.pontos_liquidos > 0 ? '+' : ''}{t.pontos_liquidos.toFixed(0)}
                </text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}