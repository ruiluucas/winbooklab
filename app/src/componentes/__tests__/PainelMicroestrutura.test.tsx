// PainelMicroestrutura, CamadaVP e o store de microestrutura.
//
// O QUE SE FIXA
//   - payload vazio (`null`) mostra "indisponível", nunca número inventado;
//   - microprice é comparado ao mid em TICKS (5 pts), não em pontos;
//   - skew vira barra de 0-100% com 50% = equilíbrio;
//   - absorção de compra é pintada de VERDE-VENDIDO (o dado mostra queda);
//   - `poc_d1_virgem` ganha destaque e rótulo próprio;
//   - a camada VP filtra linhas fora da faixa visível.
import { describe, expect, it } from 'vitest';
import { render, screen } from '@testing-library/react';
import { PainelMicroestrutura } from '../PainelMicroestrutura';
import { CamadaVP, linhasVisiveis, yDoPreco } from '../CamadaVP';
import type { Microestrutura } from '../../nucleo/tipos';

const BASE: Microestrutura = {
  poc: 171_040, vah: 172_065, val: 170_300,
  delta_total: 0,
  poc_d1: 171_100, vah_d1: 172_045, val_d1: 170_390,
  poc_d1_virgem: false,
  microprice: 171_052.5,
  book_skew: 0,
  ofi_1s: 0, ofi_5s: 0,
  absorcao: null, exaustao: null,
  dist_zona: 10,
};

// `useMercado` é substituído por um stub: o teste é do COMPONENTE, não do
// WebSocket. O throttle e a assinatura já têm teste próprio.
let mock: { m: Microestrutura | null; mid: number | null } = { m: BASE, mid: 171_050 };
vi.mock('../../hooks/useMercado', () => ({
  useMercado: (_v: string, sel: (s: unknown) => unknown) =>
    sel({ atual: { microestrutura: mock.m, mid: mock.mid } }),
}));

describe('PainelMicroestrutura', () => {
  it('mostra os níveis de VP da sessão', () => {
    mock = { m: BASE, mid: 171_050 };
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-poc').textContent).toBe('171040');
    expect(screen.getByTestId('micro-vah').textContent).toBe('172065');
    expect(screen.getByTestId('micro-val').textContent).toBe('170300');
  });

  it('sem microestrutura mostra indisponível, sem inventar zero', () => {
    mock = { m: null, mid: 171_050 };
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-vazio')).toBeTruthy();
    expect(screen.queryByTestId('micro-poc')).toBeNull();
  });

  it('microprice é medido em ticks (5 pts) contra o mid', () => {
    // 171.052,5 - 171.050 = 2,5 pts = 0,5 tick
    mock = { m: BASE, mid: 171_050 };
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-microprice-ticks').textContent).toContain('+0.5');
  });

  it('microprice negativo aparece com sinal', () => {
    mock = { m: { ...BASE, microprice: 171_037.5 }, mid: 171_050 };
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-microprice-ticks').textContent).toContain('-2.5');
  });

  it('skew zero mostra 0.00', () => {
    mock = { m: BASE, mid: 171_050 };
    const { container } = render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-skew').textContent).toBe('0.00');
    // barra em 50%
    const bar = container.querySelector('.bg-emerald-500') as HTMLElement;
    expect(bar.style.width).toBe('50%');
  });

  it('destaca o POC de D-1 quando intocado', () => {
    mock = { m: { ...BASE, poc_d1_virgem: true }, mid: 171_050 };
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-virgem')).toBeTruthy();
    expect(screen.getByTestId('micro-poc-d1').className).toContain('fuchsia');
  });

  it('sem virgem não mostra o selo', () => {
    mock = { m: BASE, mid: 171_050 };
    render(<PainelMicroestrutura />);
    expect(screen.queryByTestId('micro-virgem')).toBeNull();
  });

  it('absorção de compra é rotulada como sinal de VENDA', () => {
    // O dado mediu: absorção de compra antecedeu queda de ~10 pts.
    // Mostrar "absorção compra" sem a inversão faria o operador comprar
    // contra a estatística.
    mock = { m: { ...BASE, absorcao: 'compra' }, mid: 171_050 };
    render(<PainelMicroestrutura />);
    const badge = screen.getByTestId('micro-absorcao');
    expect(badge.textContent).toContain('venda');
    expect(badge.className).toContain('rose');
  });

  it('absorção de venda é rotulada como sinal de COMPRA', () => {
    mock = { m: { ...BASE, absorcao: 'venda' }, mid: 171_050 };
    render(<PainelMicroestrutura />);
    const badge = screen.getByTestId('micro-absorcao');
    expect(badge.textContent).toContain('compra');
    expect(badge.className).toContain('emerald');
  });

  it('exaustão aparece como badge âmbar', () => {
    mock = { m: { ...BASE, exaustao: 'alta' }, mid: 171_050 };
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-exaustao').textContent).toContain('alta');
  });

  it('sem alerta mostra o estado neutro', () => {
    mock = { m: BASE, mid: 171_050 };
    render(<PainelMicroestrutura />);
    expect(screen.getByTestId('micro-sem-alerta')).toBeTruthy();
  });
});

describe('yDoPreco', () => {
  const f = { pMin: 170_000, pMax: 172_000, altura: 600 };

  it('topo da faixa vira y=0', () => {
    expect(yDoPreco(172_000, f)).toBe(0);
  });

  it('base da faixa vira y=altura', () => {
    expect(yDoPreco(170_000, f)).toBe(600);
  });

  it('meio da faixa vira metade', () => {
    expect(yDoPreco(171_000, f)).toBe(300);
  });

  it('fora da faixa devolve null', () => {
    expect(yDoPreco(169_000, f)).toBeNull();
    expect(yDoPreco(175_000, f)).toBeNull();
  });
});

describe('linhasVisiveis', () => {
  const f = { pMin: 170_000, pMax: 172_000, altura: 600 };

  it('desenha POC, VAH, VAL e D-1 quando todos cabem', () => {
    // faixa cobre 170.000-172.100: VAH (172.065) precisa caber, senão o teste
    // mediria o filtro em vez do desenho.
    const ampla = { pMin: 170_000, pMax: 172_100, altura: 600 };
    const l = linhasVisiveis(BASE, ampla);
    const rot = l.map((x) => x.rotulo);
    expect(rot).toContain('POC');
    expect(rot).toContain('VAH');
    expect(rot).toContain('VAL');
    expect(rot).toContain('POC D-1');
  });

  it('filtra o que está fora da faixa', () => {
    const l = linhasVisiveis(BASE, { pMin: 171_000, pMax: 171_100, altura: 600 });
    expect(l.every((x) => x.preco >= 171_000 && x.preco <= 171_100)).toBe(true);
    expect(l.map((x) => x.rotulo)).toEqual(['POC D-1', 'POC']);
  });

  it('D-1 intocado muda o rótulo e engrossa a linha', () => {
    const l = linhasVisiveis({ ...BASE, poc_d1_virgem: true }, f);
    const d1 = l.find((x) => x.rotulo.startsWith('POC D-1'));
    expect(d1?.rotulo).toBe('POC D-1 intocado');
    expect(d1?.grossa).toBe(true);
  });

  it('sem microestrutura não devolve nada', () => {
    expect(linhasVisiveis(null, f)).toEqual([]);
  });
});

describe('CamadaVP', () => {
  it('renderiza um svg com as linhas', () => {
    const { container } = render(
      <CamadaVP micro={BASE} faixa={{ pMin: 170_000, pMax: 172_000, altura: 600 }} largura={800} />,
    );
    expect(screen.getByTestId('camada-vp')).toBeTruthy();
    expect(container.querySelectorAll('line').length).toBeGreaterThan(0);
  });

  it('sem faixa não renderiza', () => {
    const { container } = render(<CamadaVP micro={BASE} faixa={null} largura={800} />);
    expect(container.querySelector('svg')).toBeNull();
  });

  it('sem microestrutura não renderiza', () => {
    const { container } = render(
      <CamadaVP micro={null} faixa={{ pMin: 170_000, pMax: 172_000, altura: 600 }} largura={800} />,
    );
    expect(container.querySelector('svg')).toBeNull();
  });
});
