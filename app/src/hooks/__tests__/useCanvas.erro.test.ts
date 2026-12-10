

import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useCanvas } from '../useCanvas';
import { desenho } from '../../superficie';

function falsoCanvas() {
  return {
    width: 0,
    height: 0,
    clientWidth: 400,
    clientHeight: 200,
    getContext: () => ({
      setTransform: () => {},
      fillRect: () => {},
    }),
  } as unknown as HTMLCanvasElement;
}

describe('useCanvas — pintar que lança', () => {
  let raf: ((t: number) => void) | null = null;

  beforeEach(() => {
    desenho.erro = null;
    raf = null;
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      raf = cb as (t: number) => void;
      return 1;
    });
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});

    (globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver =
      class { observe() {} disconnect() {} };
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('não repete a pintura a cada frame depois de uma exceção', () => {
    let chamadas = 0;
    const { result } = renderHook(() =>
      useCanvas(() => {
        chamadas++;
        throw new Error('falha proposital no pintar');
      }, 0),
    );

    (result.current.ref as { current: HTMLCanvasElement | null }).current = falsoCanvas();
    result.current.invalidar();

    for (let i = 0; i < 10; i++) raf?.(i);

    expect(chamadas).toBe(1);
    expect(desenho.erro).toContain('falha proposital');
  });

  it('mantém o desenho normal quando pintar não lança', () => {
    let chamadas = 0;
    const { result } = renderHook(() =>
      useCanvas(() => { chamadas++; }, 0),
    );
    (result.current.ref as { current: HTMLCanvasElement | null }).current = falsoCanvas();
    result.current.invalidar();
    raf?.(0);
    expect(chamadas).toBe(1);
    expect(desenho.erro).toBeNull();
  });
});
