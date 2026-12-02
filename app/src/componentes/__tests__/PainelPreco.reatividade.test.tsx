// PainelPreco.reatividade.test.tsx — o gráfico aplica com a MESMA referência.
//
// BUG (02/12/2026): "o gráfico fica parado até acontecer outra coisa".
//
//   `analise.ts:73` mantém `candles = agregador.lista` — a MESMA referência
//   entre pushes (o agregador muta o candle corrente no lugar). O efeito era
//     useEffect(() => { chart.aplicar(candles) }, [ativo, candles, chart])
//   e, com a referência estável, NUNCA reexecutava. O candle corrente mudava
//   e a tela não.
//
// POR QUE ESTE TESTE EXISTE SEPARADO DO DO HOOK
//   O teste de `useMercado` prova que o hook ENTREGA a versão. Não prova que
//   o PAINEL usa essa versão nas dependências do efeito. São duas pontas: se
//   o painel esquecer a versão no array de deps, o hook continua correto e o
//   gráfico continua congelado.
//
// O QUE TRAVA
//   1. Versão nova com MESMA referência de `candles` -> `chart.aplicar` roda.
//   2. Sem versão nova -> NÃO roda (o throttle/`update` barato é legítimo).

import { render } from '@testing-library/react';
import { act } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';

const aplicar = vi.fn();

// `useChart` cria um lightweight-charts de verdade, que não existe no jsdom.
// O que este teste mede é QUANDO `aplicar` é chamado, não como o canvas
// pinta — então o mock devolve só a superfície usada pelo componente.
// O objeto devolvido é ESTÁVEL entre renders, como o `useChart` real (ele
// memoiza). Sem isso, cada render cria um `chart` novo e o efeito
// `[.., chart, ..]` dispara por identidade — o teste mediria o próprio mock,
// não o componente. Foi exatamente o que aconteceu na primeira versão
// (2 chamadas onde se esperava 1).
const chartEstavel = {
  ref: { current: null },
  aplicar,
  limpar: vi.fn(),
  redimensionar: vi.fn(),
};
vi.mock('../../hooks/useChart', () => ({
  useChart: () => chartEstavel,
}));

// O histórico vem do core por requisição; aqui não há core, e o componente
// precisa montar com o passado vazio para o teste isolar o push ao vivo.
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

/**
 * O painel usa `Tooltip` (Radix), que exige o provider acima na árvore.
 * Sem ele o render estoura com "Tooltip must be used within TooltipProvider"
 * e o teste morre no mount — não no bug que se quer medir.
 */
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
    // MESMO array entre os pushes: é o que `agregador.lista` faz.
    const candles = [CANDLE] as never[];
    useStoreMercado.setState({
      analise: { candles } as never,
      versao: { ...useStoreMercado.getState().versao, grafico: 1 },
    });

    render(comProvider(<PainelPreco ativo />));
    await act(async () => { await new Promise((r) => setTimeout(r, 60)); });

    const chamadasAntes = aplicar.mock.calls.length;

    // Candle corrente andou: MESMO array, conteúdo diferente, versão nova.
    candles[0] = { ...CANDLE, close: 178015 } as never;
    await act(async () => {
      useStoreMercado.setState({
        analise: { candles } as never,
        versao: { ...useStoreMercado.getState().versao, grafico: 2 },
      });
      // Vence a cadência de 500 ms do painel.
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
