

import { render } from '@testing-library/react';
import { act } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const aplicar = vi.fn();

const chartEstavel = {
  ref: { current: null },
  aplicar,
  limpar: vi.fn(),
  redimensionar: vi.fn(),
};
vi.mock('../../hooks/useChart', () => ({
  useChart: () => chartEstavel,
}));

vi.mock('../../hooks/useHistorico', () => ({
  useHistorico: () => ({ candles: [], estado: 'pronto', msg: null }),
}));

vi.mock('../../store/conexao', () => ({
  enviar: vi.fn(),
  registrarAck: vi.fn(),
  useConexao: (sel: (s: unknown) => unknown) => sel({ estado: 'conectado' }),
}));

import { TooltipProvider } from '../ui/tooltip';
import { PainelPreco } from '../PainelPreco';

function comProvider(ui: React.ReactElement) {
  return <TooltipProvider>{ui}</TooltipProvider>;
}
import { useStoreMercado } from '../../store/mercado';

const CANDLE = { time: 1_796_000_000, open: 178000, high: 178010, low: 177990, close: 178005 };

describe('PainelPreco — reatividade do gráfico', () => {
  beforeEach(() => {
    aplicar.mockClear();
  });

  it('aplica quando a versao muda com o MESMO array de candles', async () => {

    const candles = [CANDLE] as never[];
    useStoreMercado.setState({
      analise: { candles } as never,
      versao: { ...useStoreMercado.getState().versao, grafico: 1 },
    });

    render(comProvider(<PainelPreco ativo />));
    await act(async () => { await new Promise((r) => setTimeout(r, 60)); });

    const chamadasAntes = aplicar.mock.calls.length;

    candles[0] = { ...CANDLE, close: 178015 } as never;
    await act(async () => {
      useStoreMercado.setState({
        analise: { candles } as never,
        versao: { ...useStoreMercado.getState().versao, grafico: 2 },
      });

      await new Promise((r) => setTimeout(r, 620));
    });

    expect(aplicar.mock.calls.length, (
      'chart.aplicar NAO foi chamado com dado novo e referencia estavel: o '
      + 'grafico ficaria parado — o bug original'
    )).toBeGreaterThan(chamadasAntes);
  }, 20_000);

  it('nao aplica sem versao nova (update barato preservado)', async () => {
    const candles = [CANDLE] as never[];
    useStoreMercado.setState({
      analise: { candles } as never,
      versao: { ...useStoreMercado.getState().versao, grafico: 50 },
    });

    const { rerender } = render(comProvider(<PainelPreco ativo />));
    await act(async () => { await new Promise((r) => setTimeout(r, 60)); });
    const antes = aplicar.mock.calls.length;

    await act(async () => {
      rerender(comProvider(<PainelPreco ativo />));
      await new Promise((r) => setTimeout(r, 620));
    });

    expect(aplicar.mock.calls.length, 'aplicou sem dado novo')
      .toBe(antes);
  }, 20_000);
});
