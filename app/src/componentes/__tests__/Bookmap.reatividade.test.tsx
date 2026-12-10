

import { render } from '@testing-library/react';
import { act } from 'react';
import { describe, expect, it } from 'vitest';

import { Bookmap } from '../Bookmap';
import { desenho } from '../../../src/superficie';

function tamanhoGlobal(w = 800, h = 400) {
  for (const prop of ['clientWidth', 'clientHeight'] as const) {
    Object.defineProperty(HTMLElement.prototype, prop, {
      configurable: true,
      get(this: HTMLElement) {
        return prop === 'clientWidth' ? w : h;
      },
    });
  }
}

function coluna(ts: number) {
  const celulas: [number, number, number][] = Array.from(
    { length: 20 },
    (_, i) => [1, 178000.0 - i * 5, 10 + i] as [number, number, number],
  );
  return { ts, mid: 178000 + ts, celulas, compra: 1, venda: 1 };
}

describe('Bookmap — reatividade sem mouse', () => {
  it('repinta quando a versao muda com a MESMA referencia de colunas', async () => {

    const colunas = [coluna(1), coluna(2)] as never[];

    tamanhoGlobal();
    const { rerender } = render(
      <Bookmap colunas={colunas as never} versao={1} janelaMin={15} cadenciaMs={0} />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 80)); });

    const pinturasAntes = desenho.frames;
    expect(pinturasAntes, 'nem pintou na montagem — o teste nao mede nada').toBeGreaterThan(0);

    for (const v of [2, 3]) {
      colunas.push(coluna(v) as never);
      await act(async () => {
        rerender(
          <Bookmap colunas={colunas as never} versao={v} janelaMin={15} cadenciaMs={0} />,
        );
        await new Promise((r) => setTimeout(r, 300));
      });
    }

    expect(desenho.frames, (
      'o canvas NAO repintou com dado novo e referencia estavel: o mouse '
      + 'seria o unico gatilho — o bug original'
    )).toBeGreaterThan(pinturasAntes);
  });

  it('sem versao nova, nao repinta (throttle preservado)', async () => {
    const colunas = [coluna(1)] as never[];
    tamanhoGlobal();
    const { rerender } = render(
      <Bookmap colunas={colunas as never} versao={7} janelaMin={15} cadenciaMs={0} />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 80)); });

    const antes = desenho.frames;
    expect(antes, 'nem pintou na montagem').toBeGreaterThan(0);

    await act(async () => {
      rerender(<Bookmap colunas={colunas as never} versao={7} janelaMin={15} cadenciaMs={0} />);
      await new Promise((r) => setTimeout(r, 80));
    });

    expect(desenho.frames, (
      'repintou sem dado novo — o throttle de cadencia se perdeu'
    )).toBe(antes);
  });
});
