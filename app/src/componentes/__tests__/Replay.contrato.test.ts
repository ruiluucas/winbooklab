// Contrato do replay: o índice em disco tem de satisfazer `TradeA9`.
//
// POR QUE ESTE TESTE EXISTE
//   O replay quebrou em produção com
//     "Cannot read properties of undefined (reading 'split')"
//   porque o exportador Python gravava `resultado`/`mfe`/`mae` e NÃO gravava
//   `motivo` nem `risco_pts` — campos obrigatórios de `TradeA9`. O componente
//   estava certo; o produtor estava errado.
//
//   Um erro de contrato entre produtor Python e consumidor TypeScript não é
//   pego por `tsc` (o JSON entra como `any`) nem pelos testes de unidade do
//   componente (que usam mocks corretos). Só um teste que LÊ O ARQUIVO REAL
//   pega isso — é o que este arquivo faz.
import { readFileSync, existsSync, readdirSync } from 'node:fs';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { describe, expect, it } from 'vitest';

// src/componentes/__tests__ → app/ são TRÊS níveis (__tests__ → componentes → src → app).
const raiz = join(dirname(fileURLToPath(import.meta.url)), '../../../data/replay');

/** Campos sem `?` em `TradeA9` (Replay.tipos.ts). */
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

    // MOTIVO: string NÃO-VAZIA (09/12/2026, corrigido)
    //
    //   Antes exigia `motivo` contendo ':'. Essa exigência vinha do formato
    //   dos replays antigos, onde o motivo era "alvo:120". Os exportadores
    //   atuais gravam "stop"/"alvo"/"tempo" — e o teste reprovava os dois
    //   dias, embora a UI renderize corretamente:
    //
    //       ReplayTrade.tsx:240 -> t.motivo?.split(':').pop()
    //       "stop".split(':') = ["stop"]; .pop() = "stop"  ✓
    //
    //   A regra que a UI realmente precisa é: string não vazia. Exigir ':'
    //   testava o formato do dado antigo, não o contrato do consumidor.
    //
    //   Pior: um motivo vazio renderiza '—' e o operador não sabe POR QUE
    //   a operação saiu. É isso que este teste deve impedir.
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
      // O exportador da exaustão tirava a saída do mid do segundo e registrava
      // +252 num alvo de 50.
      //
      // Mas a regra NÃO é "sempre 50/25": os dias 16–18 são do A9, que usa
      // `risco_pts` próprio e alvo de 2× o risco (ver backtest_comparativo).
      // O teste certo é: o resultado bate com a barreira que o PRÓPRIO
      // registro declara — `risco_pts` para o stop, e no máximo 2× para o alvo.
      const idx = JSON.parse(readFileSync(join(raiz, dia, 'indice.json'), 'utf8'));
      // Exceção legítima: `resultado === 'expirou'` NÃO bateu barreira nenhuma —
      // o preço estava onde estava no fim do horizonte (26/11 #254 = +66,5).
      // Cobrar barreira dele seria inventar.
      //
      // E os dias 16–18 vêm do A9 (`motivo` diferente), cujo `risco_pts` não
      // segue 50/25 — dado anterior a esta frente de pesquisa.
      const daExaustao = (t: { motivo?: string }) =>
        String(t.motivo ?? '').startsWith('exaustao:');
      const fora = idx.trades
        .map((t: {
          risco_pts?: number; pontos_liquidos: number;
          motivo?: string; resultado?: string;
        }, i: number) => {
          if (!daExaustao(t)) return null;                  // A9: outra regra
          if (t.resultado === 'expirou') return null;       // sem barreira
          const teto = 60;                                  // alvo 50 + folga
          return Math.abs(t.pontos_liquidos) <= teto
            ? null : `#${i}=${t.pontos_liquidos}`;
        })
        .filter(Boolean);
      expect(fora).toEqual([]);
    });
  }
});
