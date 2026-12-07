// Card de fechamento (07/12/2026).
//
// O PEDIDO
//   "quando eu clicar em 'Fechar', gostaria que aparecesse um card na tela
//    perguntando se eu gostaria de fechar e com isso fechar todos os
//    containers e metatrader junto"
//
// O QUE ESTES TESTES GUARDAM
//   1. O card oferece as DUAS decisões e não fecha nada sozinho.
//   2. "Fechar tudo" e "Só o app" chamam callbacks DIFERENTES — trocar uma
//      pela outra é o defeito que deixaria o MT5 de pé quando o operador
//      pediu para desligar tudo.
//   3. Um clique duplo não dispara duas ordens de parada: o card se trava
//      depois da escolha. Duas paradas concorrentes foi o que derrubou a
//      ponte em 07/12.
//
// NOTA DE SELEÇÃO
//   O texto "Fechar tudo" aparece DUAS vezes de propósito: como título do
//   bloco explicativo e como rótulo do botão. Os testes pegam o BOTÃO por
//   role — `getByText` sozinho acha os dois e falha com "multiple elements".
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

/** O botão de rodapé (não o título do bloco explicativo). */
const botao = (rotulo: string) =>
  within(screen.getByTestId('modal-fechar')).getByRole('button', { name: rotulo });

describe('ModalFechar', () => {
  test('mostra as duas opções e explica o que cada uma desliga', () => {
    monta();
    expect(screen.getByText('Fechar o WinBookLab?')).toBeTruthy();
    // O texto precisa dizer o que acontece com o MT5: é a diferença real
    // entre as duas opções e o motivo de o card existir.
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
    // O rótulo vira "Fechando…" e os botões travam: o segundo clique é no-op.
    fireEvent.click(botao('Fechando…'));
    expect(aoFecharTudo).toHaveBeenCalledTimes(1);
  });
});
