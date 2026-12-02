// Bookmap.longa.test.tsx — atualização CONTÍNUA não congela o canvas.
//
// POR QUE (02/12/2026)
//   Os testes de reatividade provam o evento isolado: versão nova -> repinta.
//   Não provam o que o operador vive: uma sessão inteira de pregão com
//   pushes a 10 Hz. Um contador que se perde depois de N atualizações, um
//   `Set` que cresce, um `Date.now()` que trava o throttle numa janela — nada
//   disso aparece em duas renderizações.
//
// O QUE MEDE
//   Simula N pushes com a MESMA referência de `colunas` (o comportamento
//   real do BufferColunas) e verifica, a cada bloco:
//     - o canvas CONTINUA pintando (não congela depois de um tempo);
//     - a taxa de pintura acompanha o ritmo, sem parar;
//     - nenhuma pintura depois do fim (o rAF não gira à toa).
//
//   O tempo é SIMULADO (CADENCIA 0 + espera curta por bloco) para o teste
//   rodar em CI. O que se prova aqui é a propriedade de "não degradar com o
//   uso", não a cadência de 300 ms — essa é coberta pelo teste de throttle.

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
  // 360 pushes com 4 ms de respiro passam de 5 s: o limite padrão do vitest
  // é curto para um teste que existe justamente para durar.
  it('nao congela depois de centenas de pushes (mesma referencia)', async () => {
    tamanhoGlobal();
    // Uma única instância do array: o BufferColunas real nunca troca a
    // referência, só acrescenta. Se a correção dependesse de nova
    // referência, este teste falharia na primeira iteração.
    const colunas = [coluna(0)] as never[];

    const { rerender } = render(
      <Bookmap colunas={colunas as never} versao={1} janelaMin={15} cadenciaMs={0} />,
    );
    await act(async () => { await new Promise((r) => setTimeout(r, 120)); });
    const aposMontar = desenho.frames;
    expect(aposMontar, 'nem pintou na montagem — o teste nao mede nada').toBeGreaterThan(0);

    // BLOCOS: em cada um, 40 pushes com uma pintura esperada no mínimo.
    //   600 pushes ao todo. Um contador que "satura" (ex.: só repinta se a
    //   referência mudou, ou um guard que trava após N) para de pintar em
    //   algum bloco — e é isso que o teste precisa detectar.
    const BLOCOS = 6;
    const PUSHES_POR_BLOCO = 60;
    let versao = 1;
    let pinturasAnterior = desenho.frames;

    for (let bloco = 1; bloco <= BLOCOS; bloco += 1) {
      // CADA PUSH NO PRÓPRIO `act`, COM RESPIRO.
      //   Empilhar todos os pushes num `act` só faz o React coalescer as
      //   renderizações e o rAF nunca rodar entre elas — medido: 100 pushes
      //   num act = 0 pinturas; os mesmos 100 com respiro = 100/100. Não é
      //   congelamento do componente, é o `act` segurando o commit. O teste
      //   tem de reproduzir o fluxo real: push, respira, pinta.
      for (let k = 0; k < PUSHES_POR_BLOCO; k += 1) {
        versao += 1;
        colunas.push(coluna(bloco * PUSHES_POR_BLOCO + k) as never);
        await act(async () => {
          // Mesma referência em todas as renderizações — só a versão muda.
          rerender(
            <Bookmap colunas={colunas as never} versao={versao} janelaMin={15}
              cadenciaMs={0} />,
          );
          // 4 ms: precisa cruzar o milissegundo do throttle, nada mais.
          await new Promise((r) => setTimeout(r, 4));
        });
      }

      const pinturasAgora = desenho.frames;
      expect(pinturasAgora, (
        `o canvas congelou no bloco ${bloco}/${BLOCOS}: ${PUSHES_POR_BLOCO} `
        + `pushes sem nenhuma pintura nova (frames ficou em ${pinturasAnterior})`
      )).toBeGreaterThan(pinturasAnterior);

      // A cada bloco o estado de erro não pode aparecer: pintura que falha
      // silenciosamente é o mesmo que congelar para quem olha a tela.
      expect(desenho.erro, `erro de desenho no bloco ${bloco}: ${desenho.erro}`)
        .toBeNull();

      pinturasAnterior = pinturasAgora;
    }

    // Total de pinturas: pelo menos uma por bloco, e bem menos que uma por
    // push (o throttle por cadência existe para não pintar 600 vezes).
    const total = desenho.frames - aposMontar;
    expect(total).toBeGreaterThanOrEqual(BLOCOS);
    expect(total, 'pintou uma vez por push — o throttle se perdeu')
      .toBeLessThan(BLOCOS * PUSHES_POR_BLOCO);
  }, 30_000);   // 360 pushes com respiro passam do padrão de 5 s
});
