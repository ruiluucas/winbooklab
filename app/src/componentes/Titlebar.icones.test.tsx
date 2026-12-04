/**
 * ICONES DA BARRA DE TITULO (04/12/2026 — pedido do dono)
 *
 * "falta mais icones no app" > "na barra de titulo / topo (status, sessao,
 * config, fechar)".
 *
 * O QUE ESTAVA: a UI era quase toda texto. As pilulas de estado eram ponto +
 * texto, e os botoes de janela/config eram `<svg>` inline desenhados a mao.
 * O `lucide-react` estava no `package.json` desde o inicio e nao era usado
 * em NENHUM lugar (grep: so `ui/resizable.tsx`).
 *
 * O QUE ESTES TESTES TRAVAM
 *   1. cada pilula tem um icone (aria-hidden: decorativo, o texto ja nomeia)
 *   2. config, minimizar, maximizar e fechar tem icone
 *   3. nao voltou `<svg>` artesanal na titlebar
 *
 * POR QUE `aria-hidden` E O CERTO AQUI
 *   Numa pilula ("conectado"), o icone repete o que o texto ja diz. Anunciar
 *   os dois faz o leitor de tela falar "cabo conectado conectado". O icone e
 *   decorativo; o nome acessivel continua vindo do texto.
 */
import { cleanup, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

// O Titlebar le store/hooks/IPC; para testar DESENHO, todos ficam neutros.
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
    // As pílulas embrulham em `Tooltip` (radix), que exige um provider acima.
    // No app ele vem do Layout; aqui montamos só a titlebar, então o provider
    // entra no próprio teste — sem ele o componente nem monta e o motivo da
    // falha seria "Tooltip must be used within TooltipProvider", não o ícone.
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

    // Um `<path>` com coordenadas escritas a mao é a assinatura do SVG
    // artesanal. Ícone do lucide é `<path d="...">` também, mas com
    // `viewBox="0 0 24 24"` — a distinção barata é o viewBox do lucide.
    const svgs = Array.from(header!.querySelectorAll('svg'));
    expect(svgs.length).toBeGreaterThan(0);

    for (const svg of svgs) {
      expect(svg.getAttribute('viewBox'), 'SVG artesanal de 16px/12px na titlebar')
        .toBe('0 0 24 24');
    }
  });
});
