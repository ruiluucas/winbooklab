import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Info, Tooltip } from '../Tooltip';

describe('Tooltip', () => {
  it('não mostra nada até o hover', () => {
    render(
      <Tooltip texto="título">
        <button>alvo</button>
      </Tooltip>,
    );
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
    fireEvent.mouseEnter(screen.getByText('alvo'));
    expect(screen.getByRole('tooltip')).toHaveTextContent('título');
    fireEvent.mouseLeave(screen.getByText('alvo'));
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
  });

  it('quebra texto em título / subtítulo / detalhe', () => {
    render(
      <Tooltip texto={'WebSocket — conectado\nws://127.0.0.1:8765\n12 mensagens'}>
        <span>p</span>
      </Tooltip>,
    );
    fireEvent.mouseEnter(screen.getByText('p'));
    const tip = screen.getByRole('tooltip');
    expect(tip.children.length).toBe(3);
    expect(tip.children[0].className).toContain('text-[12px]');
    expect(tip.children[1].className).toContain('font-mono');
    expect(tip.children[2]).toHaveTextContent('12 mensagens');
  });

  it('abre com foco de teclado e descreve o alvo', () => {
    render(
      <Tooltip texto="dica">
        <button>foco</button>
      </Tooltip>,
    );
    const botao = screen.getByText('foco');
    fireEvent.focus(botao.parentElement!);
    expect(screen.getByRole('tooltip')).toBeInTheDocument();
    expect(botao.parentElement!).toHaveAttribute('aria-describedby');
  });

  it('Info renderiza o ícone "i" com tooltip', () => {
    render(<Info texto="explicação" />);
    fireEvent.mouseEnter(screen.getByLabelText('informação'));
    expect(screen.getByRole('tooltip')).toHaveTextContent('explicação');
  });
});
