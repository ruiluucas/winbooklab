import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { Metricas } from '../Metricas';

const stats = { n: 4, total: 141.1, mediana: 50, acerto: 50 };

describe('Metricas', () => {
  it('mostra os 6 tiles do contrato', () => {
    render(<Metricas posicao={{ entrada: 171132.5, direcao: 1 }} pernadas={246} alvo={105} stop={70} stats={stats} />);
    expect(screen.getByText('posição')).toBeInTheDocument();
    expect(screen.getByText('pernadas')).toBeInTheDocument();
    expect(screen.getByText('alvo / stop')).toBeInTheDocument();
    expect(screen.getByText('trades')).toBeInTheDocument();
    expect(screen.getByText('total (pts)')).toBeInTheDocument();
    expect(screen.getByText('acerto')).toBeInTheDocument();
    expect(screen.getByTestId('m-pernadas')).toHaveTextContent('246');
    expect(screen.getByTestId('m-alvo')).toHaveTextContent('105 / 70');
    expect(screen.getByTestId('m-acerto')).toHaveTextContent('50.0%');
  });

  it('posição comprada e vendida mudam de cor', () => {
    const { rerender } = render(
      <Metricas posicao={{ entrada: 1, direcao: 1 }} stats={stats} />,
    );
    expect(screen.getByTestId('m-posicao')).toHaveTextContent('COMPRA @ 1');
    expect(screen.getByTestId('m-posicao').className).toContain('text-bid');
    rerender(<Metricas posicao={{ entrada: 2, direcao: -1 }} stats={stats} />);
    expect(screen.getByTestId('m-posicao')).toHaveTextContent('VENDA @ 2');
    expect(screen.getByTestId('m-posicao').className).toContain('text-ask');
  });

  it('fora do mercado mostra "fora"', () => {
    render(<Metricas posicao={null} stats={stats} />);
    expect(screen.getByTestId('m-posicao')).toHaveTextContent('fora');
  });

  it('total verde no positivo, vermelho no negativo, neutro sem trade', () => {
    const { rerender } = render(<Metricas posicao={null} stats={stats} />);
    expect(screen.getByTestId('m-total')).toHaveTextContent('+141');
    expect(screen.getByTestId('m-total').className).toContain('text-ok');
    rerender(<Metricas posicao={null} stats={{ n: 2, total: -30.4, acerto: 0 }} />);
    expect(screen.getByTestId('m-total')).toHaveTextContent('-30');
    expect(screen.getByTestId('m-total').className).toContain('text-bad');
    rerender(<Metricas posicao={null} stats={{ n: 0, total: 0, acerto: 0 }} />);
    expect(screen.getByTestId('m-total').className).toContain('text-panel-txt');
    expect(screen.getByTestId('m-acerto')).toHaveTextContent('—');
  });
});
