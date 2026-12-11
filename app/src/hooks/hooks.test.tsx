import { render, renderHook } from '@testing-library/react';
import { act, useEffect, useRef } from 'react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { decidirDesenho } from './useChart.partes';
import { useCanvas } from './useCanvas';
import { CADENCIA_MS, useMercadoComVersao } from './useMercado';
import { desenho } from '../superficie';
import { useStoreMercado } from '../store/mercado';
import { volumeDoSegundo } from '../store/analise';


const candle = (time: number, close = 100) => ({
  time, open: 100, high: 101, low: 99, close,
  midOpen: 100, midHigh: 101, midLow: 99, midClose: close,
  volume: 10, nTicks: 1,
})

describe('decidirDesenho — decisão de redesenho', () => {
  it('primeira vez: setData (não há nada no gráfico)', () => {
    const d = decidirDesenho([candle(60), candle(120)], null)
    expect(d.modo).toBe('completo')
  })

  it('só o último candle mudou: update', () => {
    const d = decidirDesenho([candle(60), candle(120, 105)], [60, 120])
    expect(d.modo).toBe('atualiza')
  })

  it('candle novo empurrando a janela: update, NÃO setData', () => {

    const d = decidirDesenho(
      [candle(60), candle(120), candle(180)],
      [60, 120],
    )
    expect(d.modo).toBe('atualiza')
  })

  it('janela DESLOCADA (primeiro mudou): completo', () => {

    const d = decidirDesenho([candle(120), candle(180)], [60, 120])
    expect(d.modo).toBe('completo')
  })

  it('lista vazia: nada a fazer', () => {
    expect(decidirDesenho([], [60, 60]).modo).toBe('nada')
    expect(decidirDesenho([], null).modo).toBe('nada')
  })

  it('sem referência anterior mas com dados: completo', () => {
    expect(decidirDesenho([candle(60)], null).modo).toBe('completo')
  })

  it('o modo "atualiza" devolve SÓ o último candle (custo O(1))', () => {
    const lista = Array.from({ length: 6000 }, (_, i) => candle(60 * i))
    const d = decidirDesenho(lista, [0, 60 * 5998])
    expect(d.modo).toBe('atualiza')
    expect(d.ultimo!.time).toBe(60 * 5999)
  })
})

describe('useMercadoComVersao — contrato de atualização', () => {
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
})

describe('useCanvas — pintar que lança', () => {
function falsoCanvas() {
  return {
    width: 0,
    height: 0,
    clientWidth: 400,
    clientHeight: 200,
    getContext: () => ({
      setTransform: () => {},
      fillRect: () => {},
    }),
  } as unknown as HTMLCanvasElement;
}

describe('useCanvas — pintar que lança', () => {
  let raf: ((t: number) => void) | null = null;

  beforeEach(() => {
    desenho.erro = null;
    raf = null;
    vi.spyOn(window, 'requestAnimationFrame').mockImplementation((cb) => {
      raf = cb as (t: number) => void;
      return 1;
    });
    vi.spyOn(window, 'cancelAnimationFrame').mockImplementation(() => {});
    vi.spyOn(console, 'error').mockImplementation(() => {});

    (globalThis as unknown as { ResizeObserver: unknown }).ResizeObserver =
      class { observe() {} disconnect() {} };
  });

  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('não repete a pintura a cada frame depois de uma exceção', () => {
    let chamadas = 0;
    const { result } = renderHook(() =>
      useCanvas(() => {
        chamadas++;
        throw new Error('falha proposital no pintar');
      }, 0),
    );

    (result.current.ref as { current: HTMLCanvasElement | null }).current = falsoCanvas();
    result.current.invalidar();

    for (let i = 0; i < 10; i++) raf?.(i);

    expect(chamadas).toBe(1);
    expect(desenho.erro).toContain('falha proposital');
  });

  it('mantém o desenho normal quando pintar não lança', () => {
    let chamadas = 0;
    const { result } = renderHook(() =>
      useCanvas(() => { chamadas++; }, 0),
    );
    (result.current.ref as { current: HTMLCanvasElement | null }).current = falsoCanvas();
    result.current.invalidar();
    raf?.(0);
    expect(chamadas).toBe(1);
    expect(desenho.erro).toBeNull();
  });
});
})

type Bucket = [number, number, number]

const estado = (ts: number, buckets: Bucket[] | undefined) => ({
  ts,
  volPorSegundo: buckets,
}) as never

describe('volumeDoSegundo', () => {
  const lista: Bucket[] = [
    [1000, 5, 3],
    [1001, 10, 0],
    [1002, 0, 0],
  ]

  it('segundo presente devolve compra + venda', () => {
    expect(volumeDoSegundo(estado(1000.9, lista))).toBe(8)
    expect(volumeDoSegundo(estado(1001.2, lista))).toBe(10)
  })

  it('segundo MAIS NOVO que a lista devolve null, não 0', () => {

    expect(volumeDoSegundo(estado(1005.0, lista))).toBeNull()
    expect(volumeDoSegundo(estado(1003.0, lista))).toBeNull()
  })

  it('segundo ANTERIOR à janela devolve null', () => {
    expect(volumeDoSegundo(estado(999.0, lista))).toBeNull()
  })

  it('lista vazia ou ausente devolve null', () => {
    expect(volumeDoSegundo(estado(1000, []))).toBeNull()
    expect(volumeDoSegundo(estado(1000, undefined))).toBeNull()
  })

  it('zero real (bucket existente com 0+0) continua zero', () => {

    expect(volumeDoSegundo(estado(1002.5, lista))).toBe(0)
  })

  it('não escolhe o bucket errado quando o ts está no meio', () => {
    const grande: Bucket[] = Array.from({ length: 300 }, (_, i) => [2000 + i, i, 1])
    expect(volumeDoSegundo(estado(2150.7, grande))).toBe(150 + 1)
  })
})
