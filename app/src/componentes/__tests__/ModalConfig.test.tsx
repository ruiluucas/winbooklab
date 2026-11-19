import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { CONFIG_PADRAO, ModalConfig } from '../ModalConfig';

const base = {
  aberto: true,
  config: { ...CONFIG_PADRAO, bm: 400, paineis: 1000 },
  conexao: 'desconectado',
  urlAtual: 'ws://127.0.0.1:8765',
};

describe('ModalConfig', () => {
  it('é um dialog acessível com os campos do original', () => {
    render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={() => {}} />);
    const dlg = screen.getByRole('dialog');
    expect(dlg).toHaveAttribute('aria-modal', 'true');
    expect(dlg).toHaveAccessibleName('Configurações');
    expect(screen.getByLabelText('Endereço do WebSocket')).toHaveValue('ws://127.0.0.1:8765');
    expect(screen.getByText('Timeframe inicial')).toBeInTheDocument();
    expect(screen.getByText('Memória do bookmap')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Salvar' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Cancelar' })).toBeInTheDocument();
  });

  it('Esc fecha', () => {
    const fechar = vi.fn();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={() => {}} />);
    fireEvent.keyDown(document, { key: 'Escape' });
    expect(fechar).toHaveBeenCalledOnce();
  });

  it('clique no fundo fecha; clique no dialog não', () => {
    const fechar = vi.fn();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={() => {}} />);
    // arrastar de dentro do dialog para o fundo não fecha
    fireEvent.mouseDown(screen.getByRole('dialog'));
    fireEvent.click(screen.getByTestId('modal-fundo'));
    expect(fechar).not.toHaveBeenCalled();
    // clique que começa e termina no fundo fecha
    const fundo = screen.getByTestId('modal-fundo');
    fireEvent.mouseDown(fundo);
    fireEvent.click(fundo);
    expect(fechar).toHaveBeenCalledOnce();
  });

  it('Cancelar fecha sem salvar', () => {
    const fechar = vi.fn();
    const salvar = vi.fn();
    render(<ModalConfig {...base} aoFechar={fechar} aoSalvar={salvar} />);
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }));
    expect(fechar).toHaveBeenCalledOnce();
    expect(salvar).not.toHaveBeenCalled();
  });

  it('Salvar devolve a config editada, com números convertidos', () => {
    const salvar = vi.fn();
    render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={salvar} />);
    fireEvent.change(screen.getByLabelText('Endereço do WebSocket'), { target: { value: ' ws://10.0.0.5:9000 ' } });
    fireEvent.change(screen.getByLabelText('Bookmap'), { target: { value: '1000' } });
    fireEvent.change(screen.getByLabelText('Timeframe inicial'), { target: { value: '120:300' } });
    fireEvent.click(screen.getByRole('button', { name: 'Salvar' }));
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
    const { container, rerender } = render(<ModalConfig {...base} aoFechar={() => {}} aoSalvar={() => {}} />);
    expect(screen.getByTestId('cfg-ws-estado')).toHaveTextContent('desconectado · ws://127.0.0.1:8765');
    rerender(<ModalConfig {...base} aberto={false} aoFechar={() => {}} aoSalvar={() => {}} />);
    expect(container).toBeEmptyDOMElement();
  });
});
