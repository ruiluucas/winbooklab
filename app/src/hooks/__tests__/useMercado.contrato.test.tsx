// useMercado.contrato.test.tsx — o hook entrega MUDANÇA, não identidade.
//
// BUG (02/12/2026 — "o livro não repinta até eu mexer o mouse")
//
//   `useMercado` usa `useSyncExternalStore`. O React decide re-renderizar
//   comparando o snapshot anterior com o novo por `Object.is`. Quando o
//   seletor devolve um array/objeto mutado NO LUGAR (`s.colunas`,
//   `s.analise.candles`), a referência continua a MESMA entre atualizações:
//
//       c.v === v   -> a versão mudou, então o hook chama `seletor(s)`
//       seletor(s)  -> devolve o MESMO array (foi mutado, não trocado)
//       React       -> Object.is(igual, igual) === true -> NÃO re-renderiza
//
//   Sintomas: Bookmap só repintava quando o mouse gerava `invalidar()`;
//   o gráfico de candles ficava parado com o candle corrente mudando.
//
// CORREÇÃO: `useMercadoComVersao` entrega `{ valor, versao }` — objeto novo
// a cada atualização, sem copiar o dado. `useMercado` continua devolvendo só
// o valor (quem tem identidade natural não precisa mudar).
//
// Os testes abaixo cobrem os dois lados: a notificação que faltava E a
// otimização que não pode regredir.

import { render } from '@testing-library/react';
import { act, useEffect, useRef } from 'react';
import { describe, expect, it } from 'vitest';

import { CADENCIA_MS, useMercadoComVersao } from '../useMercado';
import { useStoreMercado } from '../../store/mercado';

/** Array mutado NO LUGAR: a identidade nunca muda, o conteúdo sim. */
function arrayEstavel(): unknown[] {
  return useStoreMercado.getState().colunas as unknown as unknown[];
}

describe('useMercadoComVersao — contrato de atualização', () => {
  it('notifica o componente mesmo com a referência do array estável', async () => {
    const colunas = [{ t: 1, v: 10 }];
    useStoreMercado.setState({
      colunas: colunas as never,
      versao: { ...useStoreMercado.getState().versao, bookmap: 1 },
    });

    let entregas = 0;
    let ultimaVersao = -1;

    function Sonda() {
      const { valor, versao } = useMercadoComVersao('bookmap', arrayEstavel as never);
      useEffect(() => {
        // Conta ENTREGAS reais ao componente, não renders do pai.
        if (versao !== ultimaVersao) {
          entregas += 1;
          ultimaVersao = versao;
        }
      }, [versao, valor]);
      return null;
    }

    render(<Sonda />);
    const antes = entregas;
    expect(antes).toBeGreaterThan(0);

    // Nova atualização: MESMO array, conteúdo diferente, versão nova.
    colunas.push({ t: 2, v: 20 });
    await act(async () => {
      useStoreMercado.setState({
        colunas: colunas as never,
        versao: { ...useStoreMercado.getState().versao, bookmap: 2 },
      });
      // Vence a janela de cadência para o hook não segurar pelo throttle.
      await new Promise((r) => setTimeout(r, CADENCIA_MS.bookmap + 50));
    });

    expect(entregas, (
      'o componente NAO foi notificado: referencia estavel fez o React '
      + 'achar que nada mudou'
    )).toBeGreaterThan(antes);
  });

  it('a fatia entregue e um objeto NOVO quando a versao muda', () => {
    // Prova direta do mecanismo: sem copiar dado, só trocando o envelope.
    const colunas = [{ t: 1, v: 10 }];
    useStoreMercado.setState({
      colunas: colunas as never,
      versao: { ...useStoreMercado.getState().versao, bookmap: 5 },
    });

    const fatias: unknown[] = [];
    function Sonda() {
      fatias.push(useMercadoComVersao('bookmap', arrayEstavel as never));
      return null;
    }

    const { rerender } = render(<Sonda />);
    act(() => {
      useStoreMercado.setState({
        versao: { ...useStoreMercado.getState().versao, bookmap: 6 },
      });
    });
    act(() => rerender(<Sonda />));

    // Duas fatias distintas entregues; o array dentro delas é o MESMO.
    const unicas = new Set(fatias);
    expect(unicas.size).toBeGreaterThan(1);
    const dentro = [...unicas].map((f) => (f as { valor: unknown }).valor);
    expect(new Set(dentro).size, 'o array foi copiado — a otimizacao regrediu').toBe(1);
  });

  it('nao entrega dentro da janela de cadencia (throttle preservado)', async () => {
    const colunas = [{ t: 1, v: 10 }];
    useStoreMercado.setState({
      colunas: colunas as never,
      versao: { ...useStoreMercado.getState().versao, bookmap: 100 },
    });

    let entregas = 0;
    function Sonda() {
      const { versao } = useMercadoComVersao('bookmap', arrayEstavel as never);
      const visto = useRef(versao);
      useEffect(() => {
        if (visto.current !== versao) {
          entregas += 1;
          visto.current = versao;
        }
      }, [versao]);
      return null;
    }

    render(<Sonda />);
    entregas = 0;

    // Três versões novas em rajada, DENTRO da janela de 300 ms.
    await act(async () => {
      for (let v = 101; v <= 103; v += 1) {
        useStoreMercado.setState({
          versao: { ...useStoreMercado.getState().versao, bookmap: v },
        });
      }
      await new Promise((r) => setTimeout(r, 20));
    });

    expect(entregas, 'o throttle de cadencia foi perdido').toBeLessThanOrEqual(1);
  });
});
