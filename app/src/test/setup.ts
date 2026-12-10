

import { vi } from 'vitest';

class ResizeObserverStub {
  private readonly cb: ResizeObserverCallback;

  constructor(cb: ResizeObserverCallback) {
    this.cb = cb;
  }

  observe(el: Element) {

    this.cb([{ target: el } as ResizeObserverEntry], this as never);
  }

  unobserve() {}

  disconnect() {}
}

globalThis.ResizeObserver = ResizeObserverStub as never;

if (!globalThis.requestAnimationFrame) {
  globalThis.requestAnimationFrame = ((cb: FrameRequestCallback) =>
    setTimeout(() => cb(performance.now()), 0) as unknown as number
  ) as never;
  globalThis.cancelAnimationFrame = ((id: number) => clearTimeout(id)) as never;
}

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
