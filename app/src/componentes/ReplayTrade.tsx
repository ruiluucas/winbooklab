

import { useEffect, useMemo, useState } from 'react';
import { Bookmap } from '../componentes/Bookmap';
import type { FaixaVisivel } from '../componentes/Bookmap';
import type { Coluna } from '../componentes/Bookmap.tipos';
import { useReplay } from '../hooks/useReplay';
import { Camadas } from './ReplayCamadas';
import { Painel } from './Tooltip';

function tsDe(iso: string): number {
  return new Date(iso).getTime() / 1000;
}

export function ReplayTrade() {
  const {
    dias, dia, indice, bloco, colunas, trades, refDia, perfilDev,
    carregando, erro, abrirDia, abrirBloco, anterior, proximo,
  } = useReplay();

  const [mostrarVP, setMostrarVP] = useState(false);

  const [mostrarDev, setMostrarDev] = useState(true);
  const [mostrarTrades, setMostrarTrades] = useState(true);

  const [janelaMin, setJanelaMin] = useState(15);

  const [faixa, setFaixa] = useState<FaixaVisivel | null>(null);

  useEffect(() => {
    if (!dia && dias.length) void abrirDia(dias[dias.length - 1]);
  }, [dias, dia, abrirDia]);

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
      {}
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-[12px] font-semibold uppercase tracking-[.7px] text-panel-dim">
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

        <label className="flex items-center gap-1 text-[11px] text-panel-dim" title="POC/HVN/LVN recalculados a cada 30 s com o volume acumulado até o instante">
          <input type="checkbox" checked={mostrarDev} onChange={(e) => setMostrarDev(e.target.checked)} />
          VP <span className="text-sky-400">móvel</span>
        </label>
        <label className="flex items-center gap-1 text-[11px] text-panel-dim" title="Perfil do pregão anterior, congelado — tracejado">
          <input type="checkbox" checked={mostrarVP} onChange={(e) => setMostrarVP(e.target.checked)} />
          VP D−1
        </label>
        <label className="flex items-center gap-1 text-[11px] text-panel-dim">
          <input type="checkbox" checked={mostrarTrades} onChange={(e) => setMostrarTrades(e.target.checked)} />
          trades
        </label>

        <span className="ml-auto flex items-center gap-3 font-mono text-[10px] text-panel-dim">
          <span title="entrada no sentido da operação">
            <span className="text-emerald-400">▲</span> compra
            <span className="ml-1.5 text-red-400">▼</span> venda
          </span>
          <span title="círculo = saída">● saída</span>
          <span>{carregando ? 'carregando…' : `${colunas.length} colunas`}</span>
        </span>
      </div>

      {erro && (
        <div className="rounded border border-red-900 bg-red-950/40 px-3 py-2 text-[11px] text-red-300">
          {erro}
        </div>
      )}

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 xl:grid-cols-[minmax(0,1fr)_260px]">
        {}
        <Painel className="min-h-0">
        {}
        <div className="relative">
          <Bookmap
            colunas={colunas as Coluna[]}
            janelaMin={janelaMin}
            onJanelaChange={setJanelaMin}
            conectado={colunas.length > 0}
            altura="clamp(380px,64vh,760px)"
            onFaixa={setFaixa}
          />
          <Camadas
            refDia={refDia}
            mostrarRef={mostrarVP}
            perfilDev={perfilDev}
            mostrarDev={mostrarDev}
            trades={tradesDoBloco}
            bloco={bloco}
            faixa={faixa}
          />
        </div>
        </Painel>

        {}
        <Painel className="min-h-0 overflow-auto">
          <div className="mb-2 text-[12px] font-semibold uppercase tracking-[.7px] text-panel-dim">
            Trades do bloco ({tradesDoBloco.length})
          </div>
          {tradesDoBloco.length === 0 ? (
            <div className="text-[11px] text-panel-dim">— nenhum trade neste bloco —</div>
          ) : (
            <ul className="flex flex-col gap-1">
              {tradesDoBloco.map((t) => {
                const ok = t.pontos_liquidos > 0;
                const suspeito = t.reancorado === false;
                return (
                  <li
                    key={`${t.sessao_id}-${t.ordem_na_sessao}`}
                    className={`rounded border px-2 py-1.5 text-[11px] ${
                      suspeito ? 'border-amber-700/60 bg-amber-950/20' : 'border-panel-border'
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span>
                        <b>#{t.ordem_na_sessao}</b>{' '}
                        {t.direcao > 0 ? 'COMPRA' : 'VENDA'}
                        {suspeito && (
                          <span
                            className="ml-1.5 text-amber-400"
                            title="preço do A9 antigo: não há book exportado neste instante, então a seta não pôde ser reancorada"
                          >
                            ⚠
                          </span>
                        )}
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
                      <span>{t.motivo?.split(':').pop() ?? '—'}</span>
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
