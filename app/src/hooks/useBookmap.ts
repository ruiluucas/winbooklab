// useBookmap — estado de interacao do bookmap (zoom, pan, hover), em refs.
//
// Por que refs e nao useState: cada evento so marca `sujo` no canvas; nenhum
// re-render acontece. Zoom/pan/hover sao imperativos, igual ao vanilla.
import { useCallback, useEffect, useRef } from 'react';
import { colunasDaJanela, geometria, janela, mL } from '../componentes/Bookmap.geometria';
import { hitTest } from '../componentes/Bookmap.hit';
import type { Coluna, Hit } from '../componentes/Bookmap.tipos';

type RefEl = { current: HTMLCanvasElement | null };
type Geo = { i0: number; i1: number; pMin: number; pMax: number };

export interface EstadoBookmap {
  zoom: React.RefObject<number | null>;
  pan: React.RefObject<number>;
  hover: React.RefObject<Hit | null>;
  geo: React.RefObject<Geo>;
}

export type Gestos = EstadoBookmap & {
  noMove: (ev: React.MouseEvent<HTMLCanvasElement>) => void;
  noDown: (ev: React.MouseEvent<HTMLCanvasElement>) => void;
  noWheel: (ev: React.WheelEvent<HTMLCanvasElement>) => void;
  enquadrar: () => void;
  limparHover: () => void;
};

export function useBookmap(
  dados: React.RefObject<Coluna[]>,
  janelaMin: number,
  ref: RefEl,
  invalidar: () => void,
): Gestos {
  const zoom = useRef<number | null>(null);
  const pan = useRef(0);
  const hover = useRef<Hit | null>(null);
  const arrastando = useRef(false);
  const arrastouX = useRef<number | null>(null);
  const geo = useRef<Geo>({ i0: 0, i1: 0, pMin: 0, pMax: 0 });

  useEffect(() => {
    zoom.current = null;
    pan.current = 0;
    hover.current = null;
  }, [janelaMin]);

  const pos = useCallback((ev: { clientX: number; clientY: number }) => {
    const r = ref.current?.getBoundingClientRect();
    return r ? { x: ev.clientX - r.left, y: ev.clientY - r.top } : { x: 0, y: 0 };
  }, [ref]);

  const noMove = useCallback((ev: React.MouseEvent<HTMLCanvasElement>) => {
    const el = ref.current;
    if (!el) return;
    const p = pos(ev);
    const cols = dados.current ?? [];
    const nJan = colunasDaJanela(cols, janelaMin);
    if (arrastando.current && arrastouX.current !== null) {
      const { gwT } = geometria(el.clientWidth, el.clientHeight);
      const jan = janela(cols.length, nJan, zoom.current, pan.current);
      const dCols = Math.round((arrastouX.current - p.x) / (gwT / Math.max(1, jan.i1 - jan.i0)));
      if (dCols !== 0) {
        const maxPan = Math.max(0, cols.length - (cols.length - nJan) - (jan.i1 - jan.i0));
        pan.current = Math.max(0, Math.min(maxPan, pan.current + dCols));
        arrastouX.current = p.x;
        invalidar();
      }
      return;
    }
    const g = geo.current;
    hover.current = hitTest(p.x, p.y, cols.slice(g.i0, g.i1), g.pMin, g.pMax, el.clientWidth, el.clientHeight);
    el.style.cursor = hover.current ? 'crosshair' : 'default';
    invalidar();
  }, [dados, invalidar, janelaMin, pos, ref]);

  const noDown = useCallback((ev: React.MouseEvent<HTMLCanvasElement>) => {
    if (ev.button !== 0) return;
    arrastando.current = true;
    arrastouX.current = pos(ev).x;
    if (ref.current) ref.current.style.cursor = 'grabbing';
  }, [pos, ref]);

  const noWheel = useCallback((ev: React.WheelEvent<HTMLCanvasElement>) => {
    const el = ref.current;
    const cols = dados.current ?? [];
    if (!el || !cols.length) return;
    ev.preventDefault();
    const total = cols.length;
    const { gwT } = geometria(el.clientWidth, el.clientHeight);
    const base = Math.max(0, total - colunasDaJanela(cols, janelaMin));
    const jan = janela(total, colunasDaJanela(cols, janelaMin), zoom.current, pan.current);
    const atual = jan.i1 - jan.i0;
    const visTotal = Math.min(atual, total - base);
    const frac = Math.max(0, Math.min(1, (pos(ev).x - mL) / gwT));
    const colSobCursor = Math.max(0, visTotal - pan.current) + frac * visTotal;
    const novo = Math.max(10, Math.min(total - base, Math.round(visTotal * (ev.deltaY < 0 ? 0.8 : 1.25))));
    if (novo === atual) return;
    zoom.current = novo >= total - base ? null : novo;
    const vis = Math.min(total - base, zoom.current || total - base);
    pan.current = Math.max(0, Math.min(total - base - vis, Math.round((total - base - vis) - (colSobCursor - frac * vis))));
    invalidar();
  }, [dados, invalidar, janelaMin, pos, ref]);

  useEffect(() => {
    const solta = () => {
      if (!arrastando.current) return;
      arrastando.current = false;
      arrastouX.current = null;
      if (ref.current) ref.current.style.cursor = 'crosshair';
    };
    window.addEventListener('mouseup', solta);
    return () => window.removeEventListener('mouseup', solta);
  }, [ref]);

  const enquadrar = useCallback(() => { zoom.current = null; pan.current = 0; invalidar(); }, [invalidar]);
  const limparHover = useCallback(() => { hover.current = null; invalidar(); }, [invalidar]);

  return { zoom, pan, hover, geo, noMove, noDown, noWheel, enquadrar, limparHover };
}
