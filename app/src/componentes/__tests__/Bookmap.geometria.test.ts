// Bookmap.geometria — a janela visível e o pan.
//
// Estes testes existem por um motivo específico: o `pan` ficou MORTO por muito
// tempo sem ninguém notar. A conta antiga era
//
//     i0 = max(base, i1 - visiveis - panCol)
//
// e como `i1 - visiveis === base`, o resultado era sempre `base` — o `- panCol`
// era anulado pelo próprio limite inferior. Arrastar não movia nada e nenhum
// teste pegava, porque não havia teste desta função. O sintoma chegou ao
// usuário: "não consigo mover pro lado com zoom habilitado".
//
// A lição: função pura de geometria precisa de teste com valor esperado, não só
// de "não lança erro".
import { describe, expect, it } from 'vitest';
import { colunasDaJanela, janela } from '../Bookmap.geometria';
import type { Coluna } from '../Bookmap.tipos';

const col = (ts: number): Coluna => ({ ts, mid: null, celulas: [], compra: 0, venda: 0 });

describe('janela', () => {
  it('sem zoom mostra a janela de tempo ancorada no FIM', () => {
    // bloco de 3600, janela comporta 1800 -> mostra as últimas 1800?
    // NÃO: `base = total - nJanela = 1800` e sem zoom `visiveis = disponiveis`,
    // então aparecem todas as colunas de `base` até o fim.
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
    // o ponto que o bug antigo quebrava: i0 TEM de mudar
    expect(comPan.i0).toBeLessThan(semPan.i0);
    // e o tamanho visível não muda ao arrastar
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
    // 1800 colunas num bloco de 1800: `base` = 0. Arrastar não move.
    // É o comportamento CORRETO — e foi a causa real do sintoma quando o
    // padrão do replay era janela de 30 min num bloco de 30 min.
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
  // Reproduz a conta do `useBookmap.noMove` sem React. É o teste que faltava:
  // o sinal estava invertido, então arrastar para a direita gerava `dCols`
  // negativo, `pan` já era 0 e o `max(0, ...)` zerava tudo.
  function arrastar(total: number, nJan: number, zoom: number | null, panIni: number, dx: number): number {
    const gwT = 632; // largura de plot medida no canvas de 708
    const j = janela(total, nJan, zoom, panIni);
    const visiveis = Math.max(1, j.i1 - j.i0);
    const porPixel = gwT / visiveis;
    // dx > 0 = arrastar para a DIREITA = puxar o passado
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
    expect(arrastar(1800, 900, null, 0, 99999)).toBe(900); // maxPan
    expect(arrastar(1800, 900, null, 0, -99999)).toBe(0);
  });

  it('no bloco real (1800 col, janela 15 min) o arrasto move de 900 até 0', () => {
    // cenário exato do usuário: bloco de 30 min, janela de 15 min
    const i0Ini = janela(1800, 900, null, 0).i0;
    expect(i0Ini).toBe(900);
    const panMax = arrastar(1800, 900, null, 0, 99999);
    expect(panMax).toBe(900);
    expect(janela(1800, 900, null, panMax).i0).toBe(0);
  });
});

describe('colunasDaJanela', () => {
  it('converte minutos em colunas pela cadência real do dado', () => {
    // 1 coluna por segundo, 10 min de dado
    const cols = Array.from({ length: 601 }, (_, k) => col(1000 + k));
    expect(colunasDaJanela(cols, 1)).toBe(60);
    expect(colunasDaJanela(cols, 5)).toBe(300);
    // nunca devolve mais que o total disponível
    expect(colunasDaJanela(cols, 60)).toBeLessThanOrEqual(cols.length);
  });

  it('cadência de 300 ms dá ~3,3 colunas por segundo', () => {
    // 201 colunas a 0,3 s = 60 s de dado -> 1 min pede ~200 colunas
    const cols = Array.from({ length: 201 }, (_, k) => col(1000 + k * 0.3));
    expect(colunasDaJanela(cols, 1)).toBe(200);
  });

  it('lista curta ou degenerada não quebra', () => {
    expect(colunasDaJanela([], 5)).toBe(0);
    expect(colunasDaJanela([col(1000)], 5)).toBe(1);
    // todos no mesmo ts -> span 0 -> devolve n
    expect(colunasDaJanela([col(1000), col(1000)], 5)).toBe(2);
  });
});
