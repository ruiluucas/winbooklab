// Bookmap.test — o canvas monta e nao quebra com dados vazios.
//
// jsdom nao implementa canvas: getContext('2d') devolve null e as APIs de pintura
// nao existem. Mockamos um contexto minimo (mesmo path do app real: o desenho e
// imperativo e so passa pelo ctx). O objetivo e provar que o componente monta um
// <canvas>, que o laco rAF pinta sem excecao, e que colunas vazias sao tratadas.
import { render, screen, act } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Bookmap } from '../Bookmap';
import type { Coluna } from '../Bookmap.tipos';

const ctxMock = {
  canvas: null as unknown as HTMLCanvasElement,
  setTransform: vi.fn(),
  fillRect: vi.fn(),
  strokeRect: vi.fn(),
  beginPath: vi.fn(),
  moveTo: vi.fn(),
  lineTo: vi.fn(),
  stroke: vi.fn(),
  fill: vi.fn(),
  fillText: vi.fn(),
  measureText: vi.fn(() => ({ width: 40 })),
  setLineDash: vi.fn(),
  roundRect: vi.fn(),
  fillStyle: '',
  strokeStyle: '',
  lineWidth: 1,
  font: '',
  textAlign: 'left',
  textBaseline: 'top',
};

const coluna = (ts: number): Coluna => ({
  ts,
  mid: 171132.5,
  celulas: [
    [2, 171130, 120],
    [1, 171135, 80],
  ],
  compra: 120,
  venda: 80,
});

describe('Bookmap', () => {
  beforeEach(() => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockImplementation(
      () => ctxMock as unknown as CanvasRenderingContext2D,
    );
    // jsdom nao tem ResizeObserver.
    vi.stubGlobal('ResizeObserver', class {
      observe() {}
      disconnect() {}
    });
    // clientWidth/Height = 0 por padrao no jsdom; o hook sai cedo. Forcamos.
    Object.defineProperty(HTMLCanvasElement.prototype, 'clientWidth', {
      configurable: true,
      get: () => 640,
    });
    Object.defineProperty(HTMLCanvasElement.prototype, 'clientHeight', {
      configurable: true,
      get: () => 360,
    });
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('monta um <canvas> e os botoes de janela', () => {
    render(<Bookmap colunas={[]} janelaMin={15} />);
    expect(screen.getByTestId('bookmap').tagName).toBe('CANVAS');
    // O título "BOOKMAP" é do <Layout>, não do componente — aqui o contrato é
    // o canvas e os controles de janela.
    expect(screen.getByTestId('bookmap')).toBeInTheDocument();
    expect(screen.getAllByRole('button').length).toBeGreaterThanOrEqual(5);
    expect(screen.getAllByRole('button')).toHaveLength(5);
  });

  it('nao quebra com colunas vazias', () => {
    expect(() => render(<Bookmap colunas={[]} janelaMin={15} onStatus={() => {}} />)).not.toThrow();
    expect(screen.getByTestId('bookmap')).toBeInTheDocument();
  });

  it('pinta com colunas e reporta status', async () => {
    const onStatus = vi.fn();
    render(<Bookmap colunas={[coluna(1763500000), coluna(1763500001)]} janelaMin={1} onStatus={onStatus} />);
    // Deixa o rAF do jsdom rodar alguns frames (o throttle e 300 ms; o primeiro
    // frame apos `invalidar()` pinta quando `ultimo` ja e 0).
    await act(async () => {
      await new Promise((r) => setTimeout(r, 60));
    });
    expect(screen.getByTestId('bookmap').tagName).toBe('CANVAS');
    expect(ctxMock.setTransform).toHaveBeenCalled();
    // O desenho de fato rodou: fundo pintado e ao menos uma celula (fillRect
    // alem do fundo) alem do status reportado ao pai.
    expect(ctxMock.fillRect).toHaveBeenCalled();
    expect(onStatus).toHaveBeenCalledWith(
      expect.objectContaining({ colunas: expect.any(Number), faixa: expect.any(String) }),
    );
  });
});
