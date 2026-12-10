
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

vi.mock('../hooks/useMercado', () => ({
  useMercado: (sel: string) => (sel === 'status'
    ? { ponte: true, ativo: true, modo: 'paper', ponteErro: null }
    : null),
}));

vi.mock('../store/conexao', () => ({
  useConexao: (sel: (s: { estado: string; url: string }) => unknown) =>
    sel({ estado: 'conectado', url: 'ws://127.0.0.1:8765' }),
}));

vi.mock('../ipc/janela', () => ({
  janela: {
    isMax: () => Promise.resolve(false),
    onState: () => () => {},
    min: () => {},
    max: () => {},
    close: () => {},
  },
}));

vi.mock('../componentes/BarraOperacao', () => ({
  BarraOperacao: () => <div data-testid="barra-operacao" />,
}));

describe('Titlebar — icones', () => {
  beforeEach(() => { vi.clearAllMocks(); });
  afterEach(() => { cleanup(); });

  async function montar() {
    const { Titlebar } = await import('./Titlebar');

    const { TooltipProvider } = await import('./Tooltip');
    render(
      <TooltipProvider>
        <Titlebar onConfig={() => {}} />
      </TooltipProvider>,
    );
  }

  it('a pilula do ws tem icone', async () => {
    await montar();
    const pilula = document.querySelector('[data-k="ws"]');
    expect(pilula, 'pílula ws não renderizou').toBeTruthy();
    expect(pilula!.querySelector('svg'), 'pílula ws está sem ícone').toBeTruthy();
  });

  it('a pilula de sessao tem icone', async () => {
    await montar();
    const pilula = document.querySelector('[data-k="sessao"]');
    expect(pilula).toBeTruthy();
    expect(pilula!.querySelector('svg'), 'pílula sessão está sem ícone').toBeTruthy();
  });

  it('as pilulas mantem o texto (o icone nao substitui o rotulo)', async () => {
    await montar();
    expect(screen.getByText('conectado')).toBeTruthy();
    expect(screen.getByText('sessão')).toBeTruthy();
  });

  it('config, minimizar, maximizar e fechar tem icone', async () => {
    await montar();

    for (const nome of ['Configurações', 'Minimizar', 'Maximizar', 'Fechar']) {
      const botao = screen.getByLabelText(nome);
      expect(botao.querySelector('svg'), `botão "${nome}" está sem ícone`).toBeTruthy();
    }
  });

  it('nao sobrou svg artesanal inline na titlebar', async () => {
    await montar();
    const header = document.querySelector('header.titlebar');
    expect(header).toBeTruthy();

    const svgs = Array.from(header!.querySelectorAll('svg'));
    expect(svgs.length).toBeGreaterThan(0);

    for (const svg of svgs) {
      expect(svg.getAttribute('viewBox'), 'SVG artesanal de 16px/12px na titlebar')
        .toBe('0 0 24 24');
    }
  });
});
