

import { render, screen, waitFor } from '../../teste/setup';
import userEvent from '@testing-library/user-event';
import { describe, expect, it } from 'vitest';
import { Info, Tooltip } from '../Tooltip';

describe('Tooltip', () => {
  it('não mostra nada até o hover', async () => {
    const u = userEvent.setup();
    render(
      <Tooltip texto="título">
        <button>alvo</button>
      </Tooltip>,
    );
    expect(screen.queryByRole('tooltip')).not.toBeInTheDocument();
    await u.hover(screen.getByText('alvo'));
    expect(await screen.findByRole('tooltip')).toHaveTextContent('título');

    await u.keyboard('{Escape}');
    await waitFor(() => expect(screen.queryByRole('tooltip')).not.toBeInTheDocument());
  });

  it('quebra texto em título / subtítulo / detalhe', async () => {
    const u = userEvent.setup();
    render(
      <Tooltip texto={'WebSocket — conectado\nws://127.0.0.1:8765\n12 mensagens'}>
        <span>p</span>
      </Tooltip>,
    );
    await u.hover(screen.getByText('p'));
    const tip = await screen.findByRole('tooltip');

    const linhas = [...tip.querySelectorAll('span')].filter((s) => s.textContent?.trim());
    expect(linhas.length).toBe(3);
    expect(linhas[0]).toHaveTextContent('WebSocket — conectado');
    expect(linhas[1].className).toContain('font-mono');
    expect(linhas[2]).toHaveTextContent('12 mensagens');
  });

  it('abre com foco de teclado e descreve o alvo', async () => {
    const u = userEvent.setup();
    render(
      <Tooltip texto="dica">
        <button>foco</button>
      </Tooltip>,
    );
    await u.tab();
    const balao = await screen.findByRole('tooltip');
    expect(balao).toHaveTextContent('dica');

    const botao = screen.getByRole('button', { name: 'foco' });
    expect(botao).toHaveAttribute('aria-describedby', balao.id);
  });

  it('Info renderiza o ícone "i" com tooltip', async () => {
    const u = userEvent.setup();
    render(<Info texto="explicação" />);
    await u.hover(screen.getByLabelText('informação'));
    expect(await screen.findByRole('tooltip')).toHaveTextContent('explicação');
  });
});
