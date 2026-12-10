

import { useCallback, useEffect, useRef } from 'react';
import { desenho } from '../superficie';

export type Pintar = (
  ctx: CanvasRenderingContext2D,
  largura: number,
  altura: number,
) => void;

export interface CanvasHandle {
  ref: React.RefObject<HTMLCanvasElement | null>;

  invalidar: () => void;

  forcar: () => void;
}

export function useCanvas(pintar: Pintar, cadenciaMs = 300): CanvasHandle {
  const ref = useRef<HTMLCanvasElement | null>(null);
  const pintarRef = useRef(pintar);
  pintarRef.current = pintar;
  const sujo = useRef(false);
  const pedido = useRef(false);
  const ultimo = useRef(0);

  const ultimoErro = useRef<string | null>(null);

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

    try {
      pintarRef.current(ctx, canvas.clientWidth, canvas.clientHeight);
      ultimo.current = Date.now();
      desenho.frames++;
    } catch (e) {
      const msg = e instanceof Error ? e.message : String(e);
      if (msg !== ultimoErro.current) {
        ultimoErro.current = msg;
        desenho.erro = msg;
        console.error('[bookmap] falha ao pintar:', e);
      }
    } finally {
      sujo.current = false;
    }
  }, [redimensionar]);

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
