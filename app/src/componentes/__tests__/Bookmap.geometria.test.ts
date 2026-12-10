

import { describe, expect, it } from 'vitest';
import { colunasDaJanela, janela } from '../Bookmap.geometria';
import type { Coluna } from '../Bookmap.tipos';

const col = (ts: number): Coluna => ({ ts, mid: null, celulas: [], compra: 0, venda: 0 });

describe('janela', () => {
  it('sem zoom mostra a janela de tempo ancorada no FIM', () => {

    const j = janela(3600, 1800, null, 0);
    expect(j.i0).toBe(1800);
    expect(j.i1).toBe(3600);
    expect(j.n).toBe(1800);
  });

  it('pan move a janela para o PASSADO', () => {
    const semPan = janela(3600, 1800, 600, 0);
    const comPan = janela(3600, 1800, 600, 900);

    expect(semPan.i0).toBe(1800);
    expect(comPan.i0).toBe(900);

    expect(comPan.i0).toBeLessThan(semPan.i0);

    expect(comPan.n).toBe(semPan.n);
  });

  it('pan é monotônico: mais pan, mais para trás', () => {
    const i0s = [0, 300, 600, 900, 1200, 1800].map((p) => janela(3600, 1800, 600, p).i0);
    for (let k = 1; k < i0s.length; k++) {
      expect(i0s[k]).toBeLessThanOrEqual(i0s[k - 1]);
    }
  });

  it('nunca sai dos limites [0, total]', () => {
    for (const pan of [0, 500, 5000, 99999]) {
      const j = janela(3600, 1800, 600, pan);
      expect(j.i0).toBeGreaterThanOrEqual(0);
      expect(j.i1).toBeLessThanOrEqual(3600);
      expect(j.i0).toBeLessThanOrEqual(j.i1);
    }
  });

  it('bloco inteiro na janela = pan sem efeito (não há para onde ir)', () => {

    for (const pan of [0, 300, 1500]) {
      const j = janela(1800, 1800, 600, pan);
      expect(j.i0).toBe(0);
      expect(j.n).toBe(600);
      expect(j.base).toBe(0);
    }
  });

  it('zoom maior que a janela de tempo é limitado ao disponível', () => {
    const j = janela(1800, 900, 5000, 0);
    expect(j.n).toBeLessThanOrEqual(900);
  });

  it('total zero não quebra', () => {
    expect(janela(0, 900, null, 0)).toEqual({ i0: 0, i1: 0, base: 0, n: 0, total: 0 });
  });

  it('pan negativo é tratado como zero', () => {
    const j = janela(3600, 1800, 600, -500);
    expect(j.i0).toBe(1800);
  });
});

describe('arrasto (sinal e escala)', () => {

  function arrastar(total: number, nJan: number, zoom: number | null, panIni: number, dx: number): number {
    const gwT = 632;
    const j = janela(total, nJan, zoom, panIni);
    const visiveis = Math.max(1, j.i1 - j.i0);
    const porPixel = gwT / visiveis;

    const dCols = Math.round(dx * porPixel);
    const maxPan = Math.max(0, total - visiveis);
    return Math.max(0, Math.min(maxPan, panIni + dCols));
  }

  it('arrastar para a DIREITA puxa o passado (pan aumenta)', () => {
    expect(arrastar(1800, 900, null, 0, 300)).toBeGreaterThan(0);
  });

  it('arrastar para a ESQUERDA a partir do passado avança (pan diminui)', () => {
    expect(arrastar(1800, 900, null, 600, -300)).toBeLessThan(600);
  });

  it('arrasto não passa do teto nem do piso', () => {
    expect(arrastar(1800, 900, null, 0, 99999)).toBe(900);
    expect(arrastar(1800, 900, null, 0, -99999)).toBe(0);
  });

  it('no bloco real (1800 col, janela 15 min) o arrasto move de 900 até 0', () => {

    const i0Ini = janela(1800, 900, null, 0).i0;
    expect(i0Ini).toBe(900);
    const panMax = arrastar(1800, 900, null, 0, 99999);
    expect(panMax).toBe(900);
    expect(janela(1800, 900, null, panMax).i0).toBe(0);
  });
});

describe('colunasDaJanela', () => {
  it('converte minutos em colunas pela cadência real do dado', () => {

    const cols = Array.from({ length: 601 }, (_, k) => col(1000 + k));
    expect(colunasDaJanela(cols, 1)).toBe(60);
    expect(colunasDaJanela(cols, 5)).toBe(300);

    expect(colunasDaJanela(cols, 60)).toBeLessThanOrEqual(cols.length);
  });

  it('cadência de 300 ms dá ~3,3 colunas por segundo', () => {

    const cols = Array.from({ length: 201 }, (_, k) => col(1000 + k * 0.3));
    expect(colunasDaJanela(cols, 1)).toBe(200);
  });

  it('lista curta ou degenerada não quebra', () => {
    expect(colunasDaJanela([], 5)).toBe(0);
    expect(colunasDaJanela([col(1000)], 5)).toBe(1);

    expect(colunasDaJanela([col(1000), col(1000)], 5)).toBe(2);
  });
});
