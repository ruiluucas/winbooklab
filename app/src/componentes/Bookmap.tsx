// Bookmap — heatmap de profundidade em <canvas>; React so reserva o elemento.
//
// O QUE E DESENHADO
//   X = tempo (uma coluna por snapshot do WS, sem agregar), Y = preco (alto em
//   cima), cor = volume parado. Azul = bid, vermelho/quente = ask, linha branca
//   = mid, barras embaixo = volume agressivo. Fuso BRT.
//
// COMO O REACT PARTICIPA
//   Quase nada: monta o <canvas>, guarda o dado mais novo em ref, delega zoom,
//   pan e hover a `useBookmap` e o desenho a `useCanvas` (rAF + throttle). Nada
//   re-renderiza durante o desenho. Nao ha <div> por celula: ~2000 nos a cada
//   300 ms travariam a tela.
//
// GESTOS (iguais ao vanilla)
//   scroll = zoom ancorado no cursor · arrastar = pan · duplo clique = enquadrar.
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
  className?: string;
}

const JANELAS = [1, 5, 15, 30, 60] as const;

export function Bookmap({
  colunas, janelaMin, cadenciaMs = 300, conectado = false, onStatus, className,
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
      <Cabecalho janelaMin={janelaMin} />
      {/* ALTURA FIXA, NÃO `flex-1`. O canvas é medido por clientHeight e
          desenhado nesse tamanho; com `flex-1` dentro de um grid de altura
          indefinida o pai crescia junto com o canvas, que crescia com o pai —
          realimentação que levava o bookmap a 1000px num viewport de 437 e
          fazia a página inteira "rolar sozinha" (o scroll acompanhava o
          documento crescendo). `h-[clamp(...)]` corta o ciclo porque a altura
          deixa de depender do conteúdo. */}
      <div className="relative h-[clamp(220px,38vh,420px)]">
        <canvas
          ref={ref}
          id="bookmap"
          data-testid="bookmap"
          className={['absolute inset-0 block h-full w-full rounded-lg border border-slate-700 bg-[#0d1117]', className].filter(Boolean).join(' ')}
          onMouseMove={gestos.noMove}
          onMouseDown={gestos.noDown}
          onMouseLeave={gestos.limparHover}
          onWheel={gestos.noWheel}
          onDoubleClick={gestos.enquadrar}
        />
      </div>
    </div>
  );
}

function Cabecalho({ janelaMin }: { janelaMin: number }) {
  return (
    <div className="mb-1 flex flex-wrap items-center gap-2">
      <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-300">Bookmap</h2>
      <div className="ml-auto flex gap-0.5 rounded-md border border-slate-700 bg-slate-950 p-0.5">
        {JANELAS.map((m) => (
          <button
            key={m}
            type="button"
            data-bm-min={m}
            aria-pressed={m === janelaMin}
            className={m === janelaMin
              ? 'rounded bg-blue-600 px-2.5 py-1 text-[11px] font-semibold text-white'
              : 'rounded px-2.5 py-1 text-[11px] text-slate-400 hover:bg-white/5 hover:text-slate-200'}
          >
            {m === 60 ? '1 h' : `${m} min`}
          </button>
        ))}
      </div>
    </div>
  );
}
