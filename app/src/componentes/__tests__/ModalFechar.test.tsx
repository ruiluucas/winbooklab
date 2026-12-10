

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

describe('ModalFechar', () => {
  test('mostra as duas opções e explica o que cada uma desliga', () => {
    monta();
    expect(screen.getByText('Fechar o WinBookLab?')).toBeTruthy();

    expect(screen.getByText(/encerra o MetaTrader e a ponte/)).toBeTruthy();
    expect(screen.getByText(/MetaTrader e a ponte\s+continuam de pé/)).toBeTruthy();
    expect(botao('Fechar tudo')).toBeTruthy();
    expect(botao('Só o app')).toBeTruthy();
  });

  test('abrir o card NÃO desliga nada por conta própria', () => {
    const { aoFecharTudo, aoFecharSoApp, aoCancelar } = monta();
    expect(aoFecharTudo).not.toHaveBeenCalled();
    expect(aoFecharSoApp).not.toHaveBeenCalled();
    expect(aoCancelar).not.toHaveBeenCalled();
  });

  test('"Fechar tudo" chama o callback de fechar tudo', () => {
    const { aoFecharTudo, aoFecharSoApp } = monta();
    fireEvent.click(botao('Fechar tudo'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
    expect(aoFecharSoApp).not.toHaveBeenCalled();
  });

  test('"Só o app" chama o callback de fechar só o app', () => {
    const { aoFecharTudo, aoFecharSoApp } = monta();
    fireEvent.click(botao('Só o app'));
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

  test('clique duplo em "Fechar tudo" dispara UMA ordem', () => {
    const { aoFecharTudo } = monta();
    fireEvent.click(botao('Fechar tudo'));

    fireEvent.click(botao('Fechando…'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
  });
});
