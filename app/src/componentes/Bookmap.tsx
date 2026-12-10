

import { useEffect, useRef } from 'react';
import { useBookmap } from '../hooks/useBookmap';
import { useCanvas } from '../hooks/useCanvas';
import { desenharBookmap } from './Bookmap.desenho';
import { colunasDaJanela, faixaSimples, janela } from './Bookmap.geometria';
import type { Coluna, Status } from './Bookmap.tipos';

export type { Coluna, Status } from './Bookmap.tipos';

export interface BookmapProps {
  colunas: Coluna[];

  versao?: number;
  janelaMin: number;
  cadenciaMs?: number;
  conectado?: boolean;
  onStatus?: (s: Status) => void;
  onJanelaChange?: (m: number) => void;
  className?: string;

  altura?: string;

  onFaixa?: (f: FaixaVisivel) => void;
}

export interface FaixaVisivel {
  tIni: number;
  tFim: number;
  pMin: number;
  pMax: number;
}

const JANELAS = [1, 5, 15, 30, 60] as const;

export function Bookmap({
  colunas, versao, janelaMin, cadenciaMs = 300, conectado = false, onStatus, onJanelaChange, className,
  altura = 'clamp(220px,38vh,420px)', onFaixa,
}: BookmapProps) {
  const dados = useRef(colunas);
  dados.current = colunas;
  const estado = useRef({ janelaMin, conectado, onStatus, onFaixa });
  estado.current = { janelaMin, conectado, onStatus, onFaixa };

  const pintarAtual = useRef<((ctx: CanvasRenderingContext2D, w: number, h: number) => void) | null>(null);

  const ultimaFaixa = useRef<FaixaVisivel | null>(null);

  const { ref, invalidar } = useCanvas((ctx, w, h) => {
    if (!pintarAtual.current) return;
    pintarAtual.current(ctx, w, h);
  }, cadenciaMs);

  const gestos = useBookmap(dados, janelaMin, ref, invalidar);

  pintarAtual.current = (ctx, w, h) => {
    const { janelaMin: jm, conectado: on, onStatus: cb, onFaixa: pub } = estado.current;
    const cols = dados.current;
    const jan = janela(cols.length, colunasDaJanela(cols, jm), gestos.zoom.current, gestos.pan.current);
    const visiveis = cols.slice(Math.max(0, jan.i0), Math.min(cols.length, jan.i1));
    const { pMin, pMax } = faixaSimples(visiveis);
    gestos.geo.current = { i0: 0, i1: visiveis.length, pMin, pMax };
    desenharBookmap(ctx, w, h, { colunas: visiveis, pMin, pMax, hover: gestos.hover.current, conectado: on });
    cb?.({ colunas: visiveis.length, faixa: `${Math.round(pMin)}–${Math.round(pMax)}` });

    if (pub && visiveis.length) {
      const tIni = visiveis[0].ts;
      const tFim = visiveis[visiveis.length - 1].ts;
      const u = ultimaFaixa.current;
      const mudou = !u || u.pMin !== pMin || u.pMax !== pMax || u.tIni !== tIni || u.tFim !== tFim;
      if (mudou) {
        ultimaFaixa.current = { tIni, tFim, pMin, pMax };
        pub({ tIni, tFim, pMin, pMax });
      }
    }
  };

  useEffect(() => { invalidar(); }, [invalidar, colunas, janelaMin, versao]);

  return (
    <div className="flex h-full min-h-[320px] w-full flex-col">
      <Cabecalho janelaMin={janelaMin} onJanelaChange={onJanelaChange} />
      {}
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
