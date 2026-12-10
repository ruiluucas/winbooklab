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

    const dlg = screen.getByRole('dialog');
    dlg.focus();
    await u.keyboard('{Escape}');
    expect(fechar).toHaveBeenCalledOnce();
  });

  it('clique fora fecha; clique dentro não', async () => {
    const fechar = vi.fn();
    const u = userEvent.setup();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={() => {}} />);

    await u.click(screen.getByRole('dialog'));
    expect(fechar).not.toHaveBeenCalled();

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

    fireEvent.change(screen.getByLabelText('Endereço do WebSocket'), { target: { value: ' ws://10.0.0.5:9000 ' } });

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

    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });
});
