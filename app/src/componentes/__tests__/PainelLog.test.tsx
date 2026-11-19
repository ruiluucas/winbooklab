import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { PainelLog } from '../PainelLog';

describe('PainelLog', () => {
  it('mostra as linhas em ordem, uma por linha', () => {
    render(<PainelLog linhas={['conectado ws://127.0.0.1:8765', 'queda #1', 'reconectando']} aoLimpar={() => {}} />);
    expect(screen.getByTestId('log-out').textContent).toBe(
      'conectado ws://127.0.0.1:8765\nqueda #1\nreconectando',
    );
  });

  it('vazio mostra "— sem saída —" e o botão fica desabilitado', () => {
    render(<PainelLog linhas={[]} aoLimpar={() => {}} />);
    expect(screen.getByTestId('log-out')).toHaveTextContent('— sem saída —');
    expect(screen.getByTestId('btn-limpar-log')).toBeDisabled();
  });

  it('botão limpar chama o callback', () => {
    const limpar = vi.fn();
    render(<PainelLog linhas={['a']} aoLimpar={limpar} />);
    fireEvent.click(screen.getByTestId('btn-limpar-log'));
    expect(limpar).toHaveBeenCalledOnce();
  });
});
