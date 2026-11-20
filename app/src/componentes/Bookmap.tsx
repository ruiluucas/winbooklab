// Bookmap — heatmap de profundidade em <canvas>; React so reserva o elemento.
//
// X = tempo (uma coluna por snapshot), Y = preco, cor = volume parado.
// O React so monta o <canvas> e guarda o dado em ref; zoom, pan e hover ficam em
// `useBookmap` e o desenho em `useCanvas` (rAF + throttle). Nada re-renderiza no
// desenho, e nao ha <div> por celula (~2000 nos a 300 ms travaria).
// Gestos: scroll = zoom, arrastar = pan, duplo clique = enquadrar.
import { useEffect, useRef } from 'react';
import { useBookmap } from '../hooks/useBookmap';
import { useCanvas } from '../hooks/useCanvas';
import { desenharBookmap } from './Bookmap.desenho';
import { colunasDaJanela, faixaSimples, janela } from './Bookmap.geometria';
import type { Coluna, Status } from './Bookmap.tipos';

export type { Coluna, Status } from './Bookmap.tipos';

export interface BookmapProps {
  colunas: Coluna[];
  janelaMin: number;
  cadenciaMs?: number;
  conectado?: boolean;
  onStatus?: (s: Status) => void;
  onJanelaChange?: (m: number) => void;
  className?: string;
  /**
   * Altura do canvas. Opcional porque o padrão serve o layout ao vivo, onde o
   * bookmap divide a tela com outros 4 painéis e precisa caber. Telas onde ele
   * é o elemento principal (modo replay) pedem mais.
   *
   * Não use `flex-1` aqui: o canvas é medido por `clientHeight` e desenhado
   * nesse tamanho — com altura indefinida o pai cresce junto com o canvas, que
   * cresce com o pai, e a página inteira rola sozinha (já ocorreu).
   */
  altura?: string;
}

const JANELAS = [1, 5, 15, 30, 60] as const;

export function Bookmap({
  colunas, janelaMin, cadenciaMs = 300, conectado = false, onStatus, onJanelaChange, className,
  altura = 'clamp(220px,38vh,420px)',
}: BookmapProps) {
  const dados = useRef(colunas);
  dados.current = colunas;
  const estado = useRef({ janelaMin, conectado, onStatus });
  estado.current = { janelaMin, conectado, onStatus };

  const pintarAtual = useRef<((ctx: CanvasRenderingContext2D, w: number, h: number) => void) | null>(null);

  const { ref, invalidar } = useCanvas((ctx, w, h) => {
    if (!pintarAtual.current) return;
    pintarAtual.current(ctx, w, h);
  }, cadenciaMs);

  const gestos = useBookmap(dados, janelaMin, ref, invalidar);

  pintarAtual.current = (ctx, w, h) => {
    const { janelaMin: jm, conectado: on, onStatus: cb } = estado.current;
    const cols = dados.current;
    const jan = janela(cols.length, colunasDaJanela(cols, jm), gestos.zoom.current, gestos.pan.current);
    const visiveis = cols.slice(Math.max(0, jan.i0), Math.min(cols.length, jan.i1));
    const { pMin, pMax } = faixaSimples(visiveis);
    gestos.geo.current = { i0: 0, i1: visiveis.length, pMin, pMax };
    desenharBookmap(ctx, w, h, { colunas: visiveis, pMin, pMax, hover: gestos.hover.current, conectado: on });
    cb?.({ colunas: visiveis.length, faixa: `${Math.round(pMin)}–${Math.round(pMax)}` });
  };

  useEffect(() => { invalidar(); }, [invalidar, colunas, janelaMin]);

  return (
    <div className="flex h-full min-h-[320px] w-full flex-col">
      <Cabecalho janelaMin={janelaMin} onJanelaChange={onJanelaChange} />
      {/* ALTURA FIXA, NÃO `flex-1`. O canvas é medido por clientHeight e
          desenhado nesse tamanho; com `flex-1` dentro de um grid de altura
          indefinida o pai crescia junto com o canvas, que crescia com o pai —
          realimentação que levava o bookmap a 1000px num viewport de 437 e
          fazia a página inteira "rolar sozinha" (o scroll acompanhava o
          documento crescendo). Uma altura explícita corta o ciclo porque
          deixa de depender do conteúdo. O valor vem da prop `altura`. */}
      <div className="relative" style={{ height: altura }}>
        <canvas
          ref={ref}
          id="bookmap"
          data-testid="bookmap"
          className={['absolute inset-0 block h-full w-full rounded-lg border border-slate-700 bg-[#0d1117]', className].filter(Boolean).join(' ')}
          onMouseMove={gestos.noMove}
          onMouseDown={gestos.noDown}
          onMouseLeave={gestos.limparHover}
          onDoubleClick={gestos.enquadrar}
        />
      </div>
    </div>
  );
}

/**
 * Só os controles de janela. O título "BOOKMAP" NÃO fica aqui: o <Layout> já
 * desenha o cabeçalho do painel, e os dois juntos apareciam duplicados na tela.
 */
function Cabecalho({ janelaMin, onJanelaChange }: {
  janelaMin: number;
  onJanelaChange?: (m: number) => void;
}) {
  return (
    <div className="mb-1 flex flex-wrap items-center gap-2">
      <div className="ml-auto flex gap-0.5 rounded-md border border-panel-border bg-bg p-0.5">
        {JANELAS.map((m) => (
          <button
            key={m}
            type="button"
            data-bm-min={m}
            aria-pressed={m === janelaMin}
            onClick={() => onJanelaChange?.(m)}
            className={m === janelaMin
              ? 'rounded bg-accent px-2.5 py-1 text-[11px] font-semibold text-white'
              : 'rounded px-2.5 py-1 text-[11px] text-panel-dim hover:bg-panel2 hover:text-panel-txt'}
          >
            {m === 60 ? '1 h' : `${m} min`}
          </button>
        ))}
      </div>
    </div>
  );
}
