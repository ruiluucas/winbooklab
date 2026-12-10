import '@testing-library/jest-dom/vitest';
import { cleanup, render as rtlRender } from '@testing-library/react';
import { afterEach, beforeAll } from 'vitest';
import { createElement, type ReactElement } from 'react';
import { TooltipProvider } from '../componentes/Tooltip';

beforeAll(() => {
  if (typeof globalThis.ResizeObserver === 'undefined') {
    globalThis.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver;
  }

  const proto = globalThis.Element?.prototype as unknown as Record<string, unknown> | undefined;
  if (proto) {
    if (typeof proto.hasPointerCapture !== 'function') proto.hasPointerCapture = () => false;
    if (typeof proto.setPointerCapture !== 'function') proto.setPointerCapture = () => {};
    if (typeof proto.releasePointerCapture !== 'function') proto.releasePointerCapture = () => {};
  }

  if (proto && typeof proto.scrollIntoView !== 'function') proto.scrollIntoView = () => {};
});

afterEach(() => cleanup());

export function render(ui: ReactElement, opcoes?: Parameters<typeof rtlRender>[1]) {
  return rtlRender(ui, {
    wrapper: ({ children }) => createElement(TooltipProvider, { skipDelayDuration: 0, children }),
    ...opcoes,
  });
}

export * from '@testing-library/react';
export { render as renderBase } from '@testing-library/react';
