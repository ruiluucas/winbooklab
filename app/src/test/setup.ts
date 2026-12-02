// setup.ts — o que o jsdom NÃO tem e os componentes usam.
//
// `ResizeObserver` e `requestAnimationFrame` não existem no jsdom, mas
// `useCanvas` depende dos dois (o canvas é medido por `clientHeight` e o
// desenho roda em rAF). Sem estes stubs, qualquer teste de componente
// morre no mount com `ReferenceError` — não com o bug que se quer medir.
//
// Os stubs são MÍNIMOS de propósito: o objetivo é deixar o efeito rodar,
// não simular layout. Para "o canvas repintou?", o que conta é se o
// desenho foi CHAMADO; coordenadas calculadas não importam.

import { vi } from 'vitest';

class ResizeObserverStub {
  private readonly cb: ResizeObserverCallback;

  constructor(cb: ResizeObserverCallback) {
    this.cb = cb;
  }

  observe(el: Element) {
    // Dispara uma vez, como o navegador faz no primeiro layout.
    this.cb([{ target: el } as ResizeObserverEntry], this as never);
  }

  unobserve() {}

  disconnect() {}
}

globalThis.ResizeObserver = ResizeObserverStub as never;

// rAF síncrono: o teste não pode esperar frames reais para ver a pintura.
if (!globalThis.requestAnimationFrame) {
  globalThis.requestAnimationFrame = ((cb: FrameRequestCallback) =>
    setTimeout(() => cb(performance.now()), 0) as unknown as number
  ) as never;
  globalThis.cancelAnimationFrame = ((id: number) => clearTimeout(id)) as never;
}

// `matchMedia` é usado por componentes que respeitam preferência de tema.
if (!globalThis.matchMedia) {
  globalThis.matchMedia = ((q: string) => ({
    matches: false,
    media: q,
    onchange: null,
    addListener: vi.fn(),
    removeListener: vi.fn(),
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
    dispatchEvent: vi.fn(() => false),
  })) as never;
}

// `HTMLCanvasElement.prototype.getContext` no jsdom NÃO existe: sem
// `@napi-rs/canvas`, ele loga "Not implemented" e devolve null. O
// `useCanvas.redimensionar()` devolve null quando não há contexto, então o
// desenho nunca roda — e um teste de "pintou?" mediria zero para sempre.
//
// Aqui instalamos um contexto 2D FALSO e mínimo: o objetivo é o efeito de
// desenho PODER rodar, não que ele pinte pixels. Cada método é um no-op que
// o código de desenho pode chamar sem estourar.
if (typeof HTMLCanvasElement !== 'undefined') {
  const ctxFalso = new Proxy({} as Record<string, unknown>, {
    get(_alvo, prop: string) {
      if (prop === 'canvas') return null;
      if (prop === 'measureText') return () => ({ width: 8 });
      if (prop === 'createLinearGradient' || prop === 'createPattern') {
        return () => ({ addColorStop: () => {} });
      }
      if (prop === 'getImageData') {
        return () => ({ data: new Uint8ClampedArray(4) });
      }
      // Qualquer outra propriedade: função no-op se for chamada, 0 se lida.
      return typeof prop === 'string' && /^[a-z]/.test(prop)
        ? () => {}
        : 0;
    },
    set() { return true; },
  });

  HTMLCanvasElement.prototype.getContext = function () {
    return ctxFalso as unknown as CanvasRenderingContext2D;
  } as never;
}
