import { render, screen } from '@testing-library/react';
import { describe, expect, it } from 'vitest';
import { LivroOfertas } from '../LivroOfertas';
import type { Nivel } from '../formato';

// 6 asks e 6 bids: o componente desenha só os 5 melhores de cada lado.
const ladder: Nivel[] = [
  [1, 171140, 5], // 6º ask — fica de fora
  [1, 171139, 10],
  [1, 171138, 20],
  [1, 171137, 40],
  [1, 171136, 80],
  [1, 171135, 160], // melhor ask
  [2, 171130, 120], // melhor bid
  [2, 171129, 60],
  [2, 171128, 30],
  [2, 171127, 15],
  [2, 171126, 8],
  [2, 171125, 4], // 6º bid — fica de fora
];

/** Cada linha tem [volume, preço] em spans irmãos; a barra é aria-hidden. */
const linhas = (raiz: Element | null) =>
  [...(raiz?.querySelectorAll('.bl') ?? [])].map((l) =>
    [...l.querySelectorAll('span:not([aria-hidden])')].map((s) => s.textContent).join(' · '),
  );

describe('LivroOfertas', () => {
  it('desenha 5 asks e 5 bids com a class .bl (o que o smoke procura)', () => {
    const { container } = render(<LivroOfertas ladder={ladder} mid={171132.5} />);
    expect(container.querySelectorAll('#asks .bl').length).toBe(5);
    expect(container.querySelectorAll('#bids .bl').length).toBe(5);
  });

  it('ask vai do pior (topo) ao melhor (junto do mid); bid do melhor ao pior', () => {
    const { container } = render(<LivroOfertas ladder={ladder} mid={171132.5} />);
    expect(linhas(container.querySelector('#asks'))).toEqual([
      '10 · 171.139',
      '20 · 171.138',
      '40 · 171.137',
      '80 · 171.136',
      '160 · 171.135',
    ]);
    expect(linhas(container.querySelector('#bids'))).toEqual([
      '120 · 171.130',
      '60 · 171.129',
      '30 · 171.128',
      '15 · 171.127',
      '8 · 171.126',
    ]);
  });

  it('barras proporcionais ao maior volume desenhado (régua = 160)', () => {
    const { container } = render(<LivroOfertas ladder={ladder} mid={171132.5} />);
    const larguras = (sel: string) =>
      [...container.querySelectorAll(`${sel} .bl > span[aria-hidden]`)].map(
        (e) => (e as HTMLElement).style.width,
      );
    // 10 -> 6%, 20 -> 13%, 40 -> 25%, 80 -> 50%, 160 -> 100%
    expect(larguras('#asks')).toEqual(['6%', '13%', '25%', '50%', '100%']);
    // 120 -> 75%, 60 -> 38%, 30 -> 19%, 15 -> 9%, 8 -> 5%
    expect(larguras('#bids')).toEqual(['75%', '38%', '19%', '9%', '5%']);
  });

  it('calcula spread, OBI e mid do próprio ladder', () => {
    render(<LivroOfertas ladder={ladder} mid={171132.5} />);
    // melhor ask 171135 − melhor bid 171130 = 5
    expect(screen.getByTestId('book-spread')).toHaveTextContent('spread 5 pts');
    // bids 233, asks 310 -> (233-310)/543 = -0.142
    expect(screen.getByTestId('book-obi').textContent?.replace(/\s/g, '')).toBe('-0.142');
    expect(screen.getByTestId('book-mid').textContent?.replace(/\s/g, '')).toBe('171.132,5');
  });

  it('props spread/obi sobrescrevem o cálculo (o core manda)', () => {
    render(<LivroOfertas ladder={ladder} mid={1} spread={12} obi={0.42} />);
    expect(screen.getByTestId('book-spread')).toHaveTextContent('spread 12 pts');
    expect(screen.getByTestId('book-obi').textContent?.replace(/\s/g, '')).toBe('+0.420');
  });

  it('ladder vazio ou ausente não quebra: tudo vira travessão', () => {
    const { container, rerender } = render(<LivroOfertas ladder={[]} mid={null} />);
    expect(container.querySelector('#asks .bl')).toBeNull();
    expect(screen.getByTestId('book-spread')).toHaveTextContent('—');
    expect(screen.getByTestId('book-mid')).toHaveTextContent('—');
    rerender(<LivroOfertas ladder={undefined as unknown as Nivel[]} mid={undefined} />);
    expect(container.querySelector('#bids .bl')).toBeNull();
  });
});
