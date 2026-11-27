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

  /** Perfil do dia anterior (fixo) — contexto histórico, tracejado. */
  const [mostrarVP, setMostrarVP] = useState(false);
  /**
   * Perfil DESENVOLVIDO (móvel) — ligado por padrão.
   *
   * É o que responde "onde o volume se acumulou ATÉ AGORA". Muda a cada ~30 s
   * conforme o dia se forma, sem nunca olhar para frente. O fixo (`mostrarVP`)
   * ficou desligado por padrão: é contexto do pregão anterior e, na mesma
   * escala do móvel, só poluía.
   */
  const [mostrarDev, setMostrarDev] = useState(true);
  const [mostrarTrades, setMostrarTrades] = useState(true);
  /**
   * Janela de tempo visível, em minutos.
   *
   * PADRÃO 15, NÃO 30 — e isso importa. Os blocos exportados têm 30 min de
   * dado. Se a janela também for de 30 min, `janela()` calcula `base = 0` e
   * `visiveis = total`: não sobra coluna fora da tela, o pan não tem para onde
   * irar e arrastar não faz nada (mesmo com a conta corrigida). Com 15 min, o
   * bloco tem sempre o dobro do necessário e o arrasto funciona desde o início.
   * O usuário também pode escolher 1/5/15/30/60 no cabeçalho.
   */
  const [janelaMin, setJanelaMin] = useState(15);
  // Faixa que o Bookmap está mostrando AGORA (após zoom/pan). Sem isso, o
  // overlay desenhava na escala do bloco inteiro e as marcações não
  // acompanhavam o zoom — o gráfico movia, as setas ficavam.
  const [faixa, setFaixa] = useState<FaixaVisivel | null>(null);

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
