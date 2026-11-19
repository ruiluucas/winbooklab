import { describe, expect, it } from 'vitest';
import { fmt, fmtP, fmtSinal, separarLadder } from '../formato';

describe('formato', () => {
  it('fmt arredonda e usa pt-BR; ausente vira travessão', () => {
    expect(fmt(171132.6)).toBe('171.133');
    expect(fmt(1200)).toBe('1.200');
    expect(fmt(null)).toBe('—');
    expect(fmt(undefined)).toBe('—');
    expect(fmt(NaN)).toBe('—');
  });

  it('fmt e fmtP nunca transformam null em zero', () => {
    expect(fmtP(null)).toBe('—');
    expect(fmtP(undefined)).toBe('—');
    expect(fmtSinal(null)).toBe('—');
  });

  it('fmtSinal só põe + no positivo', () => {
    expect(fmtSinal(97.5)).toBe('+98');
    expect(fmtSinal(-40)).toBe('-40');
    expect(fmtSinal(0)).toBe('0');
  });

  it('separarLadder corta em N e calcula maxVol só dos desenhados', () => {
    const r = separarLadder(
      [
        [2, 100, 10],
        [2, 99, 999], // 2º bid fica fora — não pode ditar a régua
        [1, 101, 50],
        [3 as unknown as 1 | 2, 98, 5], // lado inválido sai
      ],
      1,
    );
    expect(r.bidsTop.map((x) => x.p)).toEqual([100]);
    expect(r.asksTop.map((x) => x.p)).toEqual([101]);
    expect(r.maxVol).toBe(50);
  });

  it('renderiza preço sem casas decimais desnecessárias', () => {
    expect(fmtP(171132.5)).toBe('171.132,5');
  });
});
