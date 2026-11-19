// Tooltip.test — o CONTRATO do balão (agora Radix/shadcn), não a implementação.
//
// O QUE MUDOU AO TROCAR O MOTOR
//   O tooltip caseiro escutava `mouseEnter` num <span> em volta do filho, e o
//   balão era um <div> com spans dentro. Com o Radix:
//     - o gatilho é o PRÓPRIO filho (`asChild`), não um span extra;
//     - o evento é de PONTEIRO (`pointerenter`), disparado pelo userEvent;
//     - o conteúdo do balão é embrulhado pelo Radix, então contar
//       `children` diretos media a árvore dele, não a nossa. O que importa é
//       que as três linhas existam e que a 2ª seja mono (o subtítulo).
//
//   `userEvent.hover` dispara a sequência real do navegador. É o teste certo:
//   se o motor mudar de novo, ele continua medindo a mesma coisa — que o
//   operador vê o texto ao passar o mouse.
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
    // FECHAR PELO TECLADO, NÃO PELO MOUSE.
    // O Radix fecha em `pointerleave`, e no jsdom o elemento não tem geometria:
    // não há coordenada de onde "sair", então `unhover`/`hover(body)` não
    // entregam o leave e o balão fica aberto — o teste falha sem o componente
    // estar errado. `Escape` é o mesmo caminho de fechamento do Radix e não
    // depende de layout. O fechar-por-mouse é coberto no smoke (Electron real,
    // com pixels), que é onde ele pode ser medido de verdade.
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
    // As três linhas do `texto` viram três <span>; o Radix embrulha em volta,
    // então buscamos os spans que carregam o nosso conteúdo.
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
    // O Radix liga o gatilho ao balão por aria-describedby no PRÓPRIO botão
    // (não num wrapper): leitor de tela lê o texto ao focar o elemento real.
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
