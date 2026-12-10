

import { render } from '@testing-library/react';
import { act } from 'react';
import { describe, expect, it } from 'vitest';

import { Bookmap } from '../Bookmap';
import { desenho } from '../../superficie';

function tamanhoGlobal(w = 800, h = 400) {
  for (const prop of ['clientWidth', 'clientHeight'] as const) {
    Object.defineProperty(HTMLElement.prototype, prop, {
      configurable: true,
      get: () => (prop === 'clientWidth' ? w : h),
    });
  }
}

function coluna(ts: number) {
  const celulas: [number, number, number][] = Array.from(
    { length: 20 },
    (_, i) => [1, 178000 - i * 5, 10 + i] as [number, number, number],
  );
  return { ts, mid: 178000 + ts, celulas, compra: 1, venda: 1 };
}

describe('Bookmap — atualização contínua', () => {

  it('nao congela depois de centenas de pushes (mesma referencia)', async () => {
    tamanhoGlobal();

    const colunas = [coluna(0)] as never[];

    const { rerender } = render(
      <Bookmap colunas={colunas as never} versao={1} janelaMin={15} cadenciaMs={0} />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 120)); });
    const aposMontar = desenho.frames;
    expect(aposMontar, 'nem pintou na montagem — o teste nao mede nada').toBeGreaterThan(0);

    const BLOCOS = 6;
    const PUSHES_POR_BLOCO = 60;
    let versao = 1;
    let pinturasAnterior = desenho.frames;

    for (let bloco = 1; bloco <= BLOCOS; bloco += 1) {

      for (let k = 0; k < PUSHES_POR_BLOCO; k += 1) {
        versao += 1;
        colunas.push(coluna(bloco * PUSHES_POR_BLOCO + k) as never);
        await act(async () => {

          rerender(
            <Bookmap colunas={colunas as never} versao={versao} janelaMin={15}
              cadenciaMs={0} />,
          );

          await new Promise((r) => setTimeout(r, 4));
        });
      }

      const pinturasAgora = desenho.frames;
      expect(pinturasAgora, (
        `o canvas congelou no bloco ${bloco}/${BLOCOS}: ${PUSHES_POR_BLOCO} `
        + `pushes sem nenhuma pintura nova (frames ficou em ${pinturasAnterior})`
      )).toBeGreaterThan(pinturasAnterior);

      expect(desenho.erro, `erro de desenho no bloco ${bloco}: ${desenho.erro}`)
        .toBeNull();

      pinturasAnterior = pinturasAgora;
    }

    const total = desenho.frames - aposMontar;
    expect(total).toBeGreaterThanOrEqual(BLOCOS);
    expect(total, 'pintou uma vez por push — o throttle se perdeu')
      .toBeLessThan(BLOCOS * PUSHES_POR_BLOCO);
  }, 30_000);
});
