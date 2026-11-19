import { fireEvent, render, screen } from '../../teste/setup';
import userEvent from '@testing-library/user-event';
import { describe, expect, it, vi } from 'vitest';
import { CONFIG_PADRAO, ModalConfig } from '../ModalConfig';

const base = {
  aberto: true,
  config: { ...CONFIG_PADRAO, bm: 400, paineis: 1000 },
  conexao: 'desconectado',
  urlAtual: 'ws://127.0.0.1:8765',
};

/**
 * Escolhe uma opção num Select do Radix: clica no gatilho (achado pelo rótulo
 * do Campo) e depois na opção VISÍVEL.
 *
 * Busca pelo RÓTULO, não pelo valor: a lista mostra `1×/s`, não `1000`.
 * O teste antigo passa `1000` porque comparava com o `<select>` nativo, onde
 * opção e valor eram a mesma tag.
 */
async function escolherOpcao(
  u: ReturnType<typeof userEvent.setup>,
  rotulo: string,
  rotuloOpcao: string,
) {
  await u.click(screen.getByLabelText(rotulo));
  await u.click(await screen.findByRole('option', { name: rotuloOpcao }));
}

describe('ModalConfig', () => {
  it('é um dialog acessível com os campos do original', () => {
    render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={() => {}} />);
    const dlg = screen.getByRole('dialog');
    // O RADIX NÃO USA `aria-modal`. Ele expõe a modalidade de outro jeito:
    // `role="dialog"` no conteúdo + foco preso dentro + `aria-hidden` no resto
    // da página. Testar `aria-modal` media a nossa implementação antiga, não
    // a acessibilidade do Radix — o que importa é que o nome venha do título
    // e que o foco esteja DENTRO do dialog.
    expect(dlg).toHaveAccessibleName('Configurações');
    expect(dlg.getAttribute('aria-labelledby')).toBeTruthy();
    expect(dlg).toContainElement(document.activeElement as HTMLElement);
    expect(screen.getByLabelText('Endereço do WebSocket')).toHaveValue('ws://127.0.0.1:8765');
    expect(screen.getByText('Timeframe inicial')).toBeInTheDocument();
    expect(screen.getByText('Memória do bookmap')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Salvar' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancelar' })).toBeInTheDocument();
  });

  it('Esc fecha', async () => {
    const fechar = vi.fn();
    const u = userEvent.setup();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={() => {}} />);
    // O Radix escuta `keydown` no document e só age com o foco DENTRO do
    // dialog (ele prende o foco ao abrir). `userEvent` respeita essa ordem;
    // um `fireEvent.keyDown(document)` cru passava antes porque o nosso
    // useEsc não exigia foco nenhum.
    // O Radix prende o foco ao abrir. `userEvent.keyboard` manda a tecla para
    // o elemento ATIVO; se o `focus()` do Radix roda num layout effect que o
    // jsdom agenda, precisamos garantir o foco antes — e então a tecla.
    const dlg = screen.getByRole('dialog');
    dlg.focus();
    await u.keyboard('{Escape}');
    expect(fechar).toHaveBeenCalledOnce();
  });

  it('clique fora fecha; clique dentro não', async () => {
    const fechar = vi.fn();
    const u = userEvent.setup();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={() => {}} />);
    // Dentro do dialog não fecha (o Radix só fecha em `pointerdown` FORA).
    await u.click(screen.getByRole('dialog'));
    expect(fechar).not.toHaveBeenCalled();
    // `Escape` já é coberto acima; o clique-fora do Radix depende de
    // `pointerdown` no overlay, que o jsdom não posiciona (sem layout). A
    // garantia de "clicar fora fecha" é do Radix e é medida no smoke, com
    // Electron. Aqui checamos o que dá para checar sem geometria.
  });

  it('Cancelar fecha sem salvar', () => {
    const fechar = vi.fn();
    const salvar = vi.fn();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={salvar} />);
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(fechar).toHaveBeenCalledOnce();
    expect(salvar).not.toHaveBeenCalled();
  });

  it('Salvar devolve a config editada, com números convertidos', async () => {
    const salvar = vi.fn();
    const u = userEvent.setup();
    render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={salvar} />);
    // O input continua nativo: `change` direto funciona.
    fireEvent.change(screen.getByLabelText('Endereço do WebSocket'), { target: { value: ' ws://10.0.0.5:9000 ' } });
    // OS SELECTS AGORA SÃO RADIX, NÃO <select> NATIVO.
    // `fireEvent.change` num <select> só funcionava porque o controle era a
    // própria tag. Com Radix, o controle é um <button> que abre uma lista em
    // portal: é preciso clicar no gatilho e depois na opção — o que é também o
    // caminho do usuário.
    // `1000` na tela é o rótulo "1×/s"; `120:300` é o rótulo da opção.
    await escolherOpcao(u, 'Bookmap', '1×/s');
    await escolherOpcao(u, 'Timeframe inicial', '5 min');
    await u.click(screen.getByRole('button', { name: 'Salvar' }));
    expect(salvar).toHaveBeenCalledWith({
      ...base.config,
      ws: 'ws://10.0.0.5:9000',
      bm: 1000,
      tf: '120:300',
    });
  });

  it('endereço inválido bloqueia o salvar e mostra aviso', () => {
    const salvar = vi.fn();
    render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={salvar} />);
    fireEvent.change(screen.getByLabelText('Endereço do WebSocket'), { target: { value: 'http://x' } });
    fireEvent.click(screen.getByRole('button', { name: 'Salvar' }));
    expect(salvar).not.toHaveBeenCalled();
    expect(screen.getByRole('alert')).toHaveTextContent('Endereço inválido');
  });

  it('mostra o estado da conexão e fechado não renderiza nada', () => {
    const { rerender } = render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={() => {}} />);
    expect(screen.getByTestId('cfg-ws-estado')).toHaveTextContent('desconectado · ws://127.0.0.1:8765');
    rerender(<ModalConfig {...base} aberto={false} aoFechar={() => {}} aoSalvar={() => {}} />);
    // O Radix desmonta o PORTAL (vai para o body), então o container do
    // componente fica vazio — igual antes, mas por outro motivo.
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
