// Bookmap.reatividade.test.tsx — o canvas repinta sem o mouse.
//
// BUG (02/12/2026): "o livro só atualiza quando eu mexo o mouse".
//
//   `s.colunas` é mutado NO LUGAR (BufferColunas). O React comparava o
//   snapshot com `Object.is`, via a mesma referência e não re-renderizava.
//   O canvas só era redesenhado quando um evento de mouse chamava
//   `invalidar()` — daí "atualiza quando mexo o mouse".
//
// COMO MEDE
//   `useCanvas` incrementa `desenho.frames` em cada pintura BEM-SUCEDIDA
//   (useCanvas.ts:87, a "prova de rAF vivo" usada pelo smoke E2E). Esse
//   contador é a medida honesta: conta pintura real, não chamada de efeito.
//
// O QUE TRAVA
//   1. Versão nova com MESMA referência de `colunas` -> o canvas repinta.
//   2. Versão igual -> NÃO repinta (o throttle por cadência é legítimo).
//
// O teste 1 falha no código antigo (sem a prop `versao`) e passa com a
// correção.

import { render } from '@testing-library/react';
import { act } from 'react';
import { describe, expect, it } from 'vitest';

import { Bookmap } from '../Bookmap';
import { desenho } from '../../../src/superficie';

/**
 * jsdom não faz layout: `clientWidth`/`clientHeight` são sempre 0, e
 * `useCanvas.redimensionar()` devolve `null` quando w ou h é zero (correto —
 * não há o que pintar).
 *
 * Tem de ser aplicado ANTES do render: o efeito do rAF roda no mount e lê o
 * tamanho naquele instante. Definir depois deixa o primeiro quadro sem
 * pintura, e o teste mede zero.
 */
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

/**
 * Coluna no formato REAL de `Bookmap.tipos.ts:7`:
 *   celulas: [LadoMT5, preco, volume][]
 * Errar isso faz o desenho estourar (`.for is not iterable`) e o teste mede
 * zero pinturas sem dizer por quê.
 */
function coluna(ts: number) {
  const celulas: [number, number, number][] = Array.from(
    { length: 20 },
    (_, i) => [1, 178000.0 - i * 5, 10 + i] as [number, number, number],
  );
  return { ts, mid: 178000 + ts, celulas, compra: 1, venda: 1 };
}

describe('Bookmap — reatividade sem mouse', () => {
  it('repinta quando a versao muda com a MESMA referencia de colunas', async () => {
    // MESMO array entre as duas renderizações: só o conteúdo e a versão
    // mudam, exatamente como o BufferColunas do store faz.
    const colunas = [coluna(1), coluna(2)] as never[];

    tamanhoGlobal();          // ANTES do render: o rAF lê o tamanho no mount
    const { rerender } = render(
      <Bookmap colunas={colunas as never} versao={1} janelaMin={15} cadenciaMs={0} />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 80)); });

    const pinturasAntes = desenho.frames;
    expect(pinturasAntes, 'nem pintou na montagem — o teste nao mede nada').toBeGreaterThan(0);

    // Conteúdo novo no MESMO array; versão nova.
    // DUAS atualizações de propósito.
    //   `useCanvas` compara `Date.now() - ultimo < cadenciaMs`. Com a pintura
    //   de montagem no MESMO milissegundo, a primeira atualização pode cair
    //   dentro da janela e ser engolida — comportamento do throttle, não do
    //   bug. A segunda cai fora com certeza, e é ela que prova o contrato.
    //   (Verificado: v2=1 frame, v3=2, v4=3 — estabiliza a partir do segundo.)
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
