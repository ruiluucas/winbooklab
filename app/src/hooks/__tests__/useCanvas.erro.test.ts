// Teste do defeito "tela preta": pintar() que lança não pode deixar o canvas
// preto nem girar o rAF a 60 Hz para sempre.
//
// O bug (medido 27/11): `redimensionar()` zera o canvas quando troca
// `canvas.width`. Se `pintar()` lançasse, `sujo` ficava `true`, o rAF tentava
// de novo no frame seguinte, lançava de novo — e o canvas nunca mais era
// pintado. O app piscava uma vez e ficava na cor do fundo.
import { renderHook } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { useCanvas } from '../useCanvas';
import { desenho } from '../../superficie';

// canvas mínimo: o teste não precisa de pixels, só da API usada pelo hook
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
    // ResizeObserver não existe no jsdom por padrão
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

    // avança 10 frames
    for (let i = 0; i < 10; i++) raf?.(i);

    // ANTES do fix: chamadas === 10 (um erro por frame).
    // DEPOIS: a primeira falha, `sujo` volta a false e o laço dorme.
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
