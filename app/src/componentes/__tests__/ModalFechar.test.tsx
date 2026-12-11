import { render, screen, fireEvent, within } from '@testing-library/react';
import { describe, expect, test, vi } from 'vitest';
import { ModalFechar } from '../ModalFechar';

const monta = (extra: Partial<Parameters<typeof ModalFechar>[0]> = {}) => {
  const aoCancelar = vi.fn();
  const aoFecharTudo = vi.fn();
  const aoFecharSoApp = vi.fn();
  render(
    <ModalFechar
      aberto
      aoCancelar={aoCancelar}
      aoFecharTudo={aoFecharTudo}
      aoFecharSoApp={aoFecharSoApp}
      {...extra}
    />,
  );
  return { aoCancelar, aoFecharTudo, aoFecharSoApp };
};

const botao = (rotulo: string) =>
  within(screen.getByTestId('modal-fechar')).getByRole('button', { name: rotulo });
const modal = () => screen.getByTestId('modal-fechar');

describe('ModalFechar', () => {
  test('mostra as duas opções e explica o que cada uma desliga', () => {
    monta();
    expect(screen.getByText('Fechar o WinBookLab?')).toBeTruthy();
    expect(screen.getByText(/Encerra o core, o banco, o andaime, o MetaTrader e a ponte/)).toBeTruthy();
    expect(screen.getByText(/MetaTrader e ponte continuam/)).toBeTruthy();
  });

  test('nenhuma ação aparece repetida: cada opção existe UMA vez na tela', () => {
    const { aoFecharTudo } = monta();
    // O defeito era o card "Fechar tudo" + o botão "Fechar tudo" no rodapé.
    // Só há uma AÇÃO: o botão do rodapé. O card é a descrição da escolha.
    const botoes = within(modal()).getAllByRole('button').map((b) => (b.textContent || '').trim());
    expect(botoes).toEqual(['Cancelar', 'Fechar tudo']);
    // E o clique no único botão funciona de fato (não é apenas texto igual).
    fireEvent.click(botao('Fechar tudo'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
  });

  test('os cards escolhem o modo e o rodapé reflete a escolha', () => {
    monta();
    const radios = within(modal()).getAllByRole('radio');
    expect(radios).toHaveLength(2);
    // "Fechar tudo" é o caminho completo: vem pré-selecionado.
    expect((radios[0] as HTMLInputElement).checked).toBe(true);
    expect(botao('Fechar tudo')).toBeTruthy();

    fireEvent.click(radios[1]);
    expect((radios[1] as HTMLInputElement).checked).toBe(true);
    expect(screen.getByTestId('fechar-opcao-app').dataset.ativo).toBe('sim');
    expect(screen.getByTestId('fechar-opcao-tudo').dataset.ativo).toBe('nao');
    expect(botao('Fechar só o app')).toBeTruthy();
  });

  test('abrir o card NÃO desliga nada por conta própria', () => {
    const { aoFecharTudo, aoFecharSoApp, aoCancelar } = monta();
    expect(aoFecharTudo).not.toHaveBeenCalled();
    expect(aoFecharSoApp).not.toHaveBeenCalled();
    expect(aoCancelar).not.toHaveBeenCalled();
  });

  test('com "Fechar tudo" selecionado, o botão do rodapé fecha tudo', () => {
    const { aoFecharTudo, aoFecharSoApp } = monta();
    fireEvent.click(botao('Fechar tudo'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
    expect(aoFecharSoApp).not.toHaveBeenCalled();
  });

  test('com "Só o app" selecionado, o MESMO botão fecha só o app', () => {
    const { aoFecharTudo, aoFecharSoApp } = monta();
    fireEvent.click(within(modal()).getAllByRole('radio')[1]);
    fireEvent.click(botao('Fechar só o app'));
    expect(aoFecharSoApp).toHaveBeenCalledTimes(1);
    expect(aoFecharTudo).not.toHaveBeenCalled();
  });

  test('cancelar não desliga nada e volta para o app', () => {
    const { aoCancelar, aoFecharTudo, aoFecharSoApp } = monta();
    fireEvent.click(botao('Cancelar'));
    expect(aoCancelar).toHaveBeenCalledTimes(1);
    expect(aoFecharTudo).not.toHaveBeenCalled();
    expect(aoFecharSoApp).not.toHaveBeenCalled();
  });

  test('clique duplo no botão dispara UMA ordem', () => {
    const { aoFecharTudo } = monta();
    fireEvent.click(botao('Fechar tudo'));
    fireEvent.click(botao('Fechando…'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
  });
});
