import '@testing-library/jest-dom/vitest';
import { cleanup, render as rtlRender } from '@testing-library/react';
import { afterEach } from 'vitest';
import { createElement, type ReactElement } from 'react';
import { TooltipProvider } from '../componentes/Tooltip';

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
