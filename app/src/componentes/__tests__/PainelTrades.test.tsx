

import { render, screen, within } from '../../teste/setup';
import { describe, expect, it } from 'vitest';
import { PainelTrades } from '../PainelTrades';

const trades = [
  { entrada: 171132.5, saida: 171237.5, pnl: 97.5, motivo: 'alvo', dur: 42 },
  { entrada: 171200, saida: 171160, pnl: -40, motivo: 'stop', dur: 12 },
];

describe('PainelTrades', () => {
  it('sem trades mostra o placeholder', () => {
    render(<PainelTrades trades={[]} n={0} />);
    expect(screen.getByTestId('trades-out')).toHaveTextContent('— sem trades —');
    expect(screen.getByTestId('trades-status')).toHaveTextContent('—');
  });

  it('é uma tabela com cabeçalho de coluna e mais novo primeiro', () => {
    render(<PainelTrades trades={trades} n={2} mediana={30} sigma={12.4} />);
    const tabela = screen.getByRole('table');

    for (const nome of ['entrada', 'saída', 'pnl', 'motivo', 'dur']) {
      expect(within(tabela).getByRole('columnheader', { name: nome })).toBeInTheDocument();
    }
    const linhas = within(tabela).getAllByRole('row').slice(1);
    expect(linhas.length).toBe(2);

    expect(linhas[0]).toHaveTextContent('-40');
    expect(linhas[0]).toHaveTextContent('stop');
    expect(linhas[0]).toHaveTextContent('12 s');
    expect(linhas[1]).toHaveTextContent('+98');
    expect(linhas[1]).toHaveTextContent('alvo');
    expect(screen.getByTestId('trades-status')).toHaveTextContent('2 trades · mediana 30 pts · σ 12.4');
  });

  it('respeita o limite (12 por padrão) mantendo os últimos', () => {
    const muitos = Array.from({ length: 20 }, (_, i) => ({
      entrada: i,
      saida: i + 1,
      pnl: 1,
      motivo: 'alvo',
      dur: i,
    }));
    render(<PainelTrades trades={muitos} n={20} />);
    const linhas = within(screen.getByRole('table')).getAllByRole('row').slice(1);
    expect(linhas.length).toBe(12);

    expect(linhas[0]).toHaveTextContent('19 s');
  });

  it('sigma nulo não vira zero', () => {
    render(<PainelTrades trades={trades} n={2} sigma={null} />);
    expect(screen.getByTestId('trades-status')).toHaveTextContent('σ —');
  });
});
