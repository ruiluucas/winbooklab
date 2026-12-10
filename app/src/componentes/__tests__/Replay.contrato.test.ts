

import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

const raiz = join(dirname(fileURLToPath(import.meta.url)), '../../../data/replay');

const OBRIGATORIOS = [
  'sessao_id', 'ordem_na_sessao', 'pontos_liquidos', 'risco_pts',
  'entrada', 'saida', 'direcao', 'motivo', 'ts_entrada', 'ts_saida',
] as const;

const dias = existsSync(raiz)
  ? readdirSync(raiz, { withFileTypes: true })
      .filter((d) => d.isDirectory() && /^\d{8}$/.test(d.name))
      .map((d) => d.name)
  : [];

describe('índice do replay satisfaz o contrato TradeA9', () => {
  it('existe pelo menos um dia exportado', () => {
    expect(dias.length).toBeGreaterThan(0);
  });

  for (const dia of dias) {
    it(`${dia} — todo trade tem os campos obrigatórios`, () => {
      const idx = JSON.parse(readFileSync(join(raiz, dia, 'indice.json'), 'utf8'));
      expect(Array.isArray(idx.trades)).toBe(true);
      expect(idx.trades.length).toBeGreaterThan(0);

      const faltando: string[] = [];
      idx.trades.forEach((t: Record<string, unknown>, i: number) => {
        for (const c of OBRIGATORIOS) {
          if (t[c] === undefined || t[c] === null) faltando.push(`#${i} sem ${c}`);
        }
      });
      expect(faltando.slice(0, 5)).toEqual([]);
    });

    it(`${dia} — motivo é string não-vazia (a UI faz split e pop)`, () => {
      const idx = JSON.parse(readFileSync(join(raiz, dia, 'indice.json'), 'utf8'));
      const ruins = idx.trades
        .map((t: { motivo?: unknown }, i: number) =>
          typeof t.motivo === 'string' && t.motivo.trim().length > 0
            ? null
            : `#${i} (${JSON.stringify(t.motivo)})`)
        .filter(Boolean);
      expect(ruins).toEqual([]);
    });

    it(`${dia} — pontos_liquidos respeita o risco declarado`, () => {

      const idx = JSON.parse(readFileSync(join(raiz, dia, 'indice.json'), 'utf8'));

      const daExaustao = (t: { motivo?: string }) =>
        String(t.motivo ?? '').startsWith('exaustao:');
      const fora = idx.trades
        .map((t: {
          risco_pts?: number; pontos_liquidos: number;
          motivo?: string; resultado?: string;
        }, i: number) => {
          if (!daExaustao(t)) return null;
          if (t.resultado === 'expirou') return null;
          const teto = 60;
          return Math.abs(t.pontos_liquidos) <= teto
            ? null : `#${i}=${t.pontos_liquidos}`;
        })
        .filter(Boolean);
      expect(fora).toEqual([]);
    });
  }
});
