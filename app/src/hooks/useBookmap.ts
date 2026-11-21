// useBookmap — zoom, pan e hover do bookmap, em refs (zero re-render).
// A conta do zoom vive em Bookmap.zoom.ts, pura e testável.
import { useCallback, useEffect, useRef } from 'react';
import { colunasDaJanela, geometria, janela } from '../componentes/Bookmap.geometria';
import { aplicarZoom, fracDoCursor } from '../componentes/Bookmap.zoom';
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
  noWheel: (ev: { clientX: number; clientY: number; deltaY: number }) => void;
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
      const visiveis = Math.max(1, jan.i1 - jan.i0);
      const porPixel = gwT / visiveis;
      // DIREÇÃO DO ARRASTO.
      // Arrastar para a DIREITA puxa o PASSADO para a tela — como pegar o papel
      // e trazer para o lado: a janela recua (pan aumenta). Arrastar para a
      // ESQUERDA avança (pan diminui).
      //
      // A versão anterior usava `(arrastouX - p.x)`, que é o sinal CONTRÁRIO:
      // arrastar para a direita gerava dCols negativo, `pan` já era 0, e o
      // `max(0, ...)` zerava tudo — o arrasto não fazia nada. Verificado com o
      // bloco real: `dCols = round(-380 * 0.70) = -266`, `pan` travado em 0.
      const dCols = Math.round((p.x - arrastouX.current) * porPixel);
      if (dCols !== 0) {
        const maxPan = Math.max(0, cols.length - visiveis);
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

  // Listener NAO-PASSIVO (useEffect abaixo): `onWheel` do React é passivo,
  // `preventDefault()` é ignorado e a página rolava junto com o zoom.
  const noWheel = useCallback((ev: { clientX: number; clientY: number; deltaY: number }) => {
    const el = ref.current;
    const cols = dados.current ?? [];
    if (!el || !cols.length) return;
    const r = aplicarZoom(cols, janelaMin, { zoom: zoom.current, pan: pan.current },
      ev.deltaY, fracDoCursor(el, ev.clientX), el.clientWidth);
    if (r.igual) return;
    zoom.current = r.zoom;
    pan.current = r.pan;
    invalidar();
  }, [dados, invalidar, janelaMin, ref]);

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

  // `passive: false`: única forma de o preventDefault valer.
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const aoRolar = (ev: WheelEvent) => { noWheel(ev); ev.preventDefault(); };
    el.addEventListener('wheel', aoRolar, { passive: false });
    return () => el.removeEventListener('wheel', aoRolar);
  }, [ref, noWheel]);

  return { zoom, pan, hover, geo, noMove, noDown, noWheel, enquadrar, limparHover };
}
