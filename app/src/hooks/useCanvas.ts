// useCanvas — canvas imperativo dentro do React, fora do ciclo de render.
//
// POR QUE ESTE HOOK EXISTE
//   O canvas do bookmap (e o de qualquer painel pesado) nao pode ser um
//   `useEffect` que redesenha a cada state: o push do WS chega a 10 Hz e um
//   setState por mensagem re-renderizaria a arvore inteira. Aqui o React so
//   reserva o elemento; quem pinta e um laco rAF com throttle proprio, que le a
//   ref do dado "mais novo" a cada frame. Nenhum render acontece durante o
//   desenho.
//
// CONTRATO
//   `pintar(ctx, w, h)` roda no maximo 1x por `cadenciaMs` e so apos
//   `invalidar()`: mensagem marcadora e barata, desenho limitado pela cadencia.
//
// DPR E RESIZE
//   `redimensionar()` ajusta canvas.width/height para `clientWidth*dpr` e faz
//   `setTransform(dpr,0,0,dpr,0,0)`; o laco trata a tela em CSS px, como o
//   `Bookmap.desenhar` original. O ResizeObserver substitui o
//   `window.addEventListener('resize')` antigo.
import { useCallback, useEffect, useRef } from 'react';
import { desenho } from '../superficie';

export type Pintar = (
  ctx: CanvasRenderingContext2D,
  largura: number,
  altura: number,
) => void;

export interface CanvasHandle {
  ref: React.RefObject<HTMLCanvasElement | null>;
  /** Marca que ha dado novo; o proximo frame dentro da cadencia pinta. */
  invalidar: () => void;
  /** Pinta agora, ignorando o throttle (clique, hover, troca de janela). */
  forcar: () => void;
}

export function useCanvas(pintar: Pintar, cadenciaMs = 300): CanvasHandle {
  const ref = useRef<HTMLCanvasElement | null>(null);
  const pintarRef = useRef(pintar);
  pintarRef.current = pintar;
  const sujo = useRef(false);
  const pedido = useRef(false);
  const ultimo = useRef(0);

  const redimensionar = useCallback((): CanvasRenderingContext2D | null => {
    const canvas = ref.current;
    if (!canvas) return null;
    const dpr = window.devicePixelRatio || 1;
    const w = canvas.clientWidth;
    const h = canvas.clientHeight;
    if (!w || !h) return null;
    const lw = Math.round(w * dpr);
    const lh = Math.round(h * dpr);
    if (canvas.width !== lw || canvas.height !== lh) {
      canvas.width = lw;
      canvas.height = lh;
    }
    const ctx = canvas.getContext('2d');
    if (!ctx) return null;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    return ctx;
  }, []);

  const desenhar = useCallback(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const ctx = redimensionar();
    if (!ctx) return;
    pintarRef.current(ctx, canvas.clientWidth, canvas.clientHeight);
    ultimo.current = Date.now();
    sujo.current = false;
    desenho.frames++; // prova de rAF vivo para o smoke E2E (ver superficie.ts)
  }, [redimensionar]);

  // Laco: um unico rAF vivo. Fica dormindo (sem custo) ate alguem invalidar.
  useEffect(() => {
    let raf = 0;
    let vivo = true;
    const passo = () => {
      if (!vivo) return;
      raf = requestAnimationFrame(passo);
      if (!sujo.current || pedido.current) return;
      const agora = Date.now();
      if (agora - ultimo.current < cadenciaMs) return;
      pedido.current = true;
      try {
        desenhar();
      } finally {
        pedido.current = false;
      }
    };
    raf = requestAnimationFrame(passo);
    return () => {
      vivo = false;
      cancelAnimationFrame(raf);
    };
  }, [cadenciaMs, desenhar]);

  // Resize (inclusive o primeiro layout, via observer) marca sujo.
  useEffect(() => {
    const canvas = ref.current;
    if (!canvas) return;
    const obs = new ResizeObserver(() => {
      sujo.current = true;
    });
    obs.observe(canvas);
    return () => obs.disconnect();
  }, []);

  const invalidar = useCallback(() => {
    sujo.current = true;
  }, []);

  const forcar = useCallback(() => {
    pedido.current = false;
    desenhar();
  }, [desenhar]);

  return { ref, invalidar, forcar };
}
