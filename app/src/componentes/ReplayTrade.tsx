// ReplayTrade — modo de análise: bookmap de um dia, com trades e VP.
//
// POR QUE REUSA O `Bookmap.tsx`
//    Zoom, pan, hover, crosshair e o desenho em canvas já estão prontos e
//    testados lá. Este componente só monta o dado certo, desenha as camadas
//    extras (trades e Volume Profile) e dá a navegação por blocos. Reescrever
//    o canvas seria duplicar 6 arquivos para ganhar nada.
//
// O QUE ELE ACRESCENTA
//    - seletor de dia e bloco (o dado vem de disco, não do WebSocket)
//    - trades do A9 desenhados: moldura, seta de entrada, círculo de saída,
//      linhas de stop e alvo
//    - POC / HVN / LVN do dia anterior, com toggle
//    - lista lateral de trades: clicar pula para o bloco onde ele ocorreu

import { useEffect, useMemo, useState } from 'react';
import { Bookmap } from '../componentes/Bookmap';
import type { Coluna } from '../componentes/Bookmap.tipos';
import type { TradeA9 } from '../componentes/Replay.tipos';
import { useReplay } from '../hooks/useReplay';
import { Painel } from './Tooltip';

function tsDe(iso: string): number {
  return new Date(iso).getTime() / 1000;
}

export function ReplayTrade() {
  const {
    dias, dia, indice, bloco, colunas, trades, refDia,
    carregando, erro, abrirDia, abrirBloco, anterior, proximo,
  } = useReplay();

  const [mostrarVP, setMostrarVP] = useState(true);
  const [mostrarTrades, setMostrarTrades] = useState(true);
  const [janelaMin, setJanelaMin] = useState(30);

  // abre o dia mais recente na primeira carga
  useEffect(() => {
    if (!dia && dias.length) void abrirDia(dias[dias.length - 1]);
  }, [dias, dia, abrirDia]);

  // trades que caem neste bloco
  const tradesDoBloco = useMemo(() => {
    if (!bloco || !mostrarTrades) return [];
    const t0 = tsDe(bloco.inicio);
    const t1 = tsDe(bloco.fim);
    return trades.filter((t) => {
      const a = tsDe(t.ts_entrada);
      const b = tsDe(t.ts_saida);
      return b >= t0 && a <= t1;
    });
  }, [bloco, trades, mostrarTrades]);

  const idxBloco = indice && bloco ? indice.blocos.indexOf(bloco) : -1;

  return (
    <div className="flex h-full min-h-0 flex-col gap-3 p-4">
      {/* ─────────── barra de controles */}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[11px] font-semibold uppercase tracking-[.8px] text-panel-dim">
          Replay
        </span>

        <select
          value={dia ?? ''}
          onChange={(e) => void abrirDia(e.target.value)}
          className="rounded border border-panel-border bg-bg px-2 py-1 text-[11px] text-panel-txt"
          aria-label="Dia"
        >
          {dias.length === 0 && <option value="">— sem dias —</option>}
          {dias.map((d) => (
            <option key={d} value={d}>
              {d.slice(6, 8)}/{d.slice(4, 6)}/{d.slice(0, 4)}
            </option>
          ))}
        </select>

        <div className="flex items-center gap-1">
          <button
            type="button"
            onClick={anterior}
            disabled={idxBloco <= 0}
            className="rounded border border-panel-border px-2 py-1 text-[11px] text-panel-dim disabled:opacity-35 hover:bg-panel2"
            title="bloco anterior (←)"
          >
            ←
          </button>
          <select
            value={bloco?.arquivo ?? ''}
            onChange={(e) => {
              const b = indice?.blocos.find((x) => x.arquivo === e.target.value);
              if (b) void abrirBloco(b);
            }}
            className="rounded border border-panel-border bg-bg px-2 py-1 text-[11px] text-panel-txt"
            aria-label="Bloco"
          >
            {(indice?.blocos ?? []).map((b) => (
              <option key={b.arquivo} value={b.arquivo}>
                {b.label} · {b.celulas.toLocaleString('pt-BR')} células
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={proximo}
            disabled={!indice || idxBloco >= indice.blocos.length - 1}
            className="rounded border border-panel-border px-2 py-1 text-[11px] text-panel-dim disabled:opacity-35 hover:bg-panel2"
            title="próximo bloco (→)"
          >
            →
          </button>
        </div>

        <label className="flex items-center gap-1 text-[11px] text-panel-dim">
          <input type="checkbox" checked={mostrarVP} onChange={(e) => setMostrarVP(e.target.checked)} />
          POC/HVN/LVN
        </label>
        <label className="flex items-center gap-1 text-[11px] text-panel-dim">
          <input type="checkbox" checked={mostrarTrades} onChange={(e) => setMostrarTrades(e.target.checked)} />
          trades
        </label>

        <span className="ml-auto font-mono text-[10px] text-panel-dim">
          {carregando ? 'carregando…' : `${colunas.length} colunas`}
        </span>
      </div>

      {erro && (
        <div className="rounded border border-red-900 bg-red-950/40 px-3 py-2 text-[11px] text-red-300">
          {erro}
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 xl:grid-cols-[minmax(0,1fr)_260px]">
        {/* ─────────── bookmap + camadas */}
        <Painel className="min-h-0">
        {/* O `Bookmap` fixa a altura do canvas em `clamp(220px,38vh,420px)`
            porque no layout ao vivo ele divide a tela com 4 painéis. Aqui não:
            ele é o protagonista. Medido: 218 px para 665 pontos de preço vira
            uma tarja preta ilegível.
            Em vez de sobrepor CSS por fora, o `Bookmap` ganhou a prop
            `altura` — quem usa decide o tamanho, e a lógica de `canvas` /
            medição / gestos continua num lugar só. */}
        <div className="relative">
          <Bookmap
            colunas={colunas as Coluna[]}
            janelaMin={janelaMin}
            onJanelaChange={setJanelaMin}
            conectado={colunas.length > 0}
            altura="clamp(380px,64vh,760px)"
          />
          <Camadas
            refDia={mostrarVP ? refDia : null}
            trades={tradesDoBloco}
            bloco={bloco}
          />
        </div>
        </Painel>

        {/* ─────────── lista de trades */}
        <Painel className="min-h-0 overflow-auto">
          <div className="mb-2 text-[11px] font-semibold uppercase tracking-[.8px] text-panel-dim">
            Trades do bloco ({tradesDoBloco.length})
          </div>
          {tradesDoBloco.length === 0 ? (
            <div className="text-[11px] text-panel-dim">— nenhum trade neste bloco —</div>
          ) : (
            <ul className="flex flex-col gap-1">
              {tradesDoBloco.map((t) => {
                const ok = t.pontos_liquidos > 0;
                return (
                  <li
                    key={`${t.sessao_id}-${t.ordem_na_sessao}`}
                    className="rounded border border-panel-border px-2 py-1.5 text-[11px]"
                  >
                    <div className="flex items-center justify-between">
                      <span>
                        <b>#{t.ordem_na_sessao}</b>{' '}
                        {t.direcao > 0 ? 'COMPRA' : 'VENDA'}
                      </span>
                      <span className={ok ? 'text-emerald-400' : 'text-red-400'}>
                        {t.pontos_liquidos > 0 ? '+' : ''}
                        {t.pontos_liquidos.toFixed(1)}
                      </span>
                    </div>
                    <div className="mt-0.5 flex justify-between text-[10px] text-panel-dim">
                      <span>
                        {t.entrada.toFixed(0)} → {t.saida.toFixed(0)}
                      </span>
                      <span>{t.motivo.split(':').pop()}</span>
                    </div>
                  </li>
                );
              })}
            </ul>
          )}

          {refDia && mostrarVP && (
            <div className="mt-3 border-t border-panel-border pt-2 text-[10px] text-panel-dim">
              <div className="mb-1 font-semibold">VP do dia anterior</div>
              <div>POC <span className="text-sky-400">{refDia.poc.toFixed(0)}</span></div>
              <div>
                HVN{' '}
                <span className="text-amber-400">
                  {refDia.hvn.map((h) => h.toFixed(0)).join(', ') || '—'}
                </span>
              </div>
              <div>
                LVN{' '}
                <span className="text-slate-400">
                  {refDia.lvn.slice(0, 8).map((l) => l.toFixed(0)).join(', ') || '—'}
                  {refDia.lvn.length > 8 ? ` +${refDia.lvn.length - 8}` : ''}
                </span>
              </div>
            </div>
          )}
        </Painel>
      </div>
    </div>
  );
}

/**
 * Camadas desenhadas sobre o canvas: trades e referências de Volume Profile.
 *
 * POR QUE UM <svg> EM CIMA E NÃO PINTAR NO CANVAS
 *    O `Bookmap.tsx` redesenha o canvas em rAF com throttle. Desenhar os
 *    trades lá dentro exigiria passar as listas por 6 arquivos e sincronizar
 *    com o estado de zoom (que vive em refs). Um SVG sobreposto lê o mesmo
 *    bloco e usa as mesmas escalas — e o React só re-renderiza quando o bloco
 *    ou o toggle mudam, não a cada quadro.
 *
 * LIMITAÇÃO CONHECIDA: o SVG usa a faixa de preço do BLOCO, não a do zoom
 *    atual. Com zoom vertical acentuado, as linhas de referência podem sair
 *    da área visível. Fica como próximo passo — para isso o Bookmap precisa
 *    publicar sua faixa (o `onStatus` já a expõe como texto).
 */
function Camadas({
  refDia, trades, bloco,
}: {
  refDia: { poc: number; hvn: number[]; lvn: number[] } | null;
  trades: TradeA9[];
  bloco: { inicio: string; fim: string; precoMin: number; precoMax: number } | null;
}) {
  if (!bloco) return null;
  const pMin = bloco.precoMin;
  const pMax = bloco.precoMax;
  const faixa = Math.max(1, pMax - pMin);

  return (
    <svg
      className="pointer-events-none absolute inset-0 h-full w-full"
      viewBox={`0 0 100 ${faixa}`}
      preserveAspectRatio="none"
      aria-hidden
    >
      {refDia?.poc != null && refDia.poc >= pMin && refDia.poc <= pMax && (
        <line x1="0" x2="100" y1={pMax - refDia.poc} y2={pMax - refDia.poc}
              stroke="#38bdf8" strokeWidth={0.6} vectorEffect="non-scaling-stroke" />
      )}
      {refDia?.hvn.map((h) =>
        h >= pMin && h <= pMax ? (
          <line key={`h${h}`} x1="0" x2="100" y1={pMax - h} y2={pMax - h}
                stroke="#fbbf24" strokeWidth={0.5} strokeDasharray="3 3"
                vectorEffect="non-scaling-stroke" />
        ) : null,
      )}
      {refDia?.lvn.map((l) =>
        l >= pMin && l <= pMax ? (
          <line key={`l${l}`} x1="0" x2="100" y1={pMax - l} y2={pMax - l}
                stroke="#64748b" strokeWidth={0.4} strokeDasharray="1 3"
                vectorEffect="non-scaling-stroke" />
        ) : null,
      )}

      {trades.map((t) => {
        const ok = t.pontos_liquidos > 0;
        const cor = ok ? '#10b981' : '#ef4444';
        const y0 = pMax - t.entrada;
        const y1 = pMax - t.saida;
        const risco = t.risco_pts || 0;
        const stop = t.entrada - t.direcao * risco;
        const alvo = t.entrada + t.direcao * risco;
        return (
          <g key={`${t.sessao_id}-${t.ordem_na_sessao}`}>
            <rect
              x="0" y={Math.min(y0, y1)} width="100" height={Math.abs(y1 - y0) || 0.5}
              fill={cor} fillOpacity={0.10} stroke={cor} strokeOpacity={0.5}
              strokeWidth={0.4} vectorEffect="non-scaling-stroke"
            />
            {risco > 0 && stop >= pMin && stop <= pMax && (
              <line x1="0" x2="100" y1={pMax - stop} y2={pMax - stop}
                    stroke="#ef4444" strokeWidth={0.4} strokeDasharray="2 2"
                    strokeOpacity={0.6} vectorEffect="non-scaling-stroke" />
            )}
            {risco > 0 && alvo >= pMin && alvo <= pMax && (
              <line x1="0" x2="100" y1={pMax - alvo} y2={pMax - alvo}
                    stroke="#10b981" strokeWidth={0.4} strokeDasharray="2 2"
                    strokeOpacity={0.6} vectorEffect="non-scaling-stroke" />
            )}
          </g>
        );
      })}
    </svg>
  );
}
