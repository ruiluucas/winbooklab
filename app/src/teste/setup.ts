import '@testing-library/jest-dom/vitest';
import { cleanup, render as rtlRender } from '@testing-library/react';
import { afterEach, beforeAll } from 'vitest';
import { createElement, type ReactElement } from 'react';
import { TooltipProvider } from '../componentes/Tooltip';

// O jsdom NÃO tem ResizeObserver, e o ScrollArea do Radix precisa dele para
// medir a viewport (decide se a barra aparece e qual o tamanho do polegar).
// Sem este stub, todo teste que renderiza um ScrollArea morre no commit do
// layout effect com "ReferenceError: ResizeObserver is not defined" — um erro
// de ambiente que parece defeito do componente.
//
// O stub não mede nada de verdade (o jsdom não tem layout): cumpre o contrato
// (observe/unobserve/disconnect) para o efeito rodar sem explodir. Medição
// real de scroll é no smoke, com Electron.
beforeAll(() => {
  if (typeof globalThis.ResizeObserver === 'undefined') {
    globalThis.ResizeObserver = class {
      observe() {}
      unobserve() {}
      disconnect() {}
    } as unknown as typeof ResizeObserver;
  }

  // `hasPointerCapture`/`setPointerCapture` também não existem no jsdom, e o
  // Select do Radix chama os dois ao abrir (ele captura o ponteiro para fechar
  // a lista ao clicar fora). Sem estes stubs o teste morre com
  // "TypeError: target.hasPointerCapture is not a function" e a lista NUNCA
  // monta — o erro aparece como "Unable to find role=option", que parece
  // defeito do componente.
  const proto = globalThis.Element?.prototype as unknown as Record<string, unknown> | undefined;
  if (proto) {
    if (typeof proto.hasPointerCapture !== 'function') proto.hasPointerCapture = () => false;
    if (typeof proto.setPointerCapture !== 'function') proto.setPointerCapture = () => {};
    if (typeof proto.releasePointerCapture !== 'function') proto.releasePointerCapture = () => {};
  }
  // O Radix Select mede o item para posicionar a lista; `scrollIntoView` idem.
  if (proto && typeof proto.scrollIntoView !== 'function') proto.scrollIntoView = () => {};
});

afterEach(() => cleanup());

/**
 * `render` com os providers que a árvore real tem.
 *
 * POR QUE ESTA SOBRESCRITA
 *   O Radix exige `<TooltipProvider>` acima de qualquer `Tooltip`. No app ele
 *   está no `main.tsx`; nos testes, cada arquivo renderiza o componente
 *   isolado e nenhum tem o provider — então cinco arquivos de teste morreram
 *   inteiros com "must be used within TooltipProvider".
 *
 *   A alternativa era editar os cinco (`render(<TooltipProvider>...)`) e
 *   lembrar disso em todo teste novo. Aqui o provider nasce com o render e a
 *   regra vale para sempre.
 */
export function render(ui: ReactElement, opcoes?: Parameters<typeof rtlRender>[1]) {
  return rtlRender(ui, {
    wrapper: ({ children }) => createElement(TooltipProvider, { skipDelayDuration: 0, children }),
    ...opcoes,
  });
}

// Reexporta o resto (screen, fireEvent, waitFor, act…) intacto.
export * from '@testing-library/react';
export { render as renderBase } from '@testing-library/react';
