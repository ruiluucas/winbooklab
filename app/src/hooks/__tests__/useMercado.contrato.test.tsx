

import { render } from '@testing-library/react';
import { act, useEffect, useRef } from 'react';
import { describe, expect, it } from 'vitest';

import { CADENCIA_MS, useMercadoComVersao } from '../useMercado';
import { useStoreMercado } from '../../store/mercado';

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

    colunas.push({ t: 2, v: 20 });
    await act(async () => {
      useStoreMercado.setState({
        colunas: colunas as never,
        versao: { ...useStoreMercado.getState().versao, bookmap: 2 },
      });

      await new Promise((r) => setTimeout(r, CADENCIA_MS.bookmap + 50));
    });

    expect(entregas, (
      'o componente NAO foi notificado: referencia estavel fez o React '
      + 'achar que nada mudou'
    )).toBeGreaterThan(antes);
  });

  it('a fatia entregue e um objeto NOVO quando a versao muda', () => {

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

  it('seletor que monta objeto NAO remonta quando os valores sao iguais', async () => {
    const sel = (s: { atual: unknown }) => ({ a: 1, b: s.atual });
    useStoreMercado.setState({
      atual: 'X' as never,
      versao: { ...useStoreMercado.getState().versao, status: 200 },
    });

    const fatias: unknown[] = [];
    function Sonda() {
      fatias.push(useMercadoComVersao('status', sel as never));
      return null;
    }

    render(<Sonda />);
    const antes = fatias[fatias.length - 1];

    await act(async () => {
      useStoreMercado.setState({
        versao: { ...useStoreMercado.getState().versao, status: 201 },
        ultimoFrame: {} as never,
      });
      await new Promise((r) => setTimeout(r, CADENCIA_MS.status + 50));
    });

    const depois = fatias[fatias.length - 1] as { valor: unknown; versao: number };
    const antesF = antes as { valor: unknown; versao: number };
    expect(
      depois.valor,
      'objeto novo com os mesmos valores trocou a referencia do valor — falta shallow compare',
    ).toBe(antesF.valor);
    expect(depois.versao).toBeGreaterThan(antesF.versao);
  });
});
