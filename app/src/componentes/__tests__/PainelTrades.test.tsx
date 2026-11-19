import { render, screen } from '@testing-library/react';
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

  it('formata cabeçalho e linhas, mais novo primeiro', () => {
    render(<PainelTrades trades={trades} n={2} mediana={30} sigma={12.4} />);
    const out = screen.getByTestId('trades-out').textContent ?? '';
    const [cab, primeira, segunda] = out.split('\n');
    expect(cab).toMatch(/entrada\s+saida\s+pnl\s+motivo\s+dur/);
    expect(primeira).toContain('-40');
    expect(primeira).toContain('stop');
    expect(primeira).toContain('12 s');
    expect(segunda).toContain('+98');
    expect(segunda).toContain('alvo');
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
    const linhas = (screen.getByTestId('trades-out').textContent ?? '').split('\n');
    expect(linhas.length).toBe(1 + 12);
    expect(linhas[1]).toContain('19 s');
  });

  it('sigma nulo não vira zero', () => {
    render(<PainelTrades trades={trades} n={2} sigma={null} />);
    expect(screen.getByTestId('trades-status')).toHaveTextContent('σ —');
  });
});
