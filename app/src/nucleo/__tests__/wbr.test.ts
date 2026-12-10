import { readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { describe, expect, it } from 'vitest';

import { ehWbr, lerWbr, MAGIC } from '../wbr';

const SNAPSHOT_BYTES = 28;

/** O arquivo é gerado pelo Python e conferido aqui.
 *
 * A geração roda com:
 *   DB_PASSWORD=... PYTHONPATH=core/python python -m winbookcore.replay.gerar \
 *     --dia 2026-12-08 --saida app/src/nucleo/__tests__/fixtures/dia.wbr
 *
 * Se o layout mudar em formato.py e não aqui, este teste quebra — é o
 * contrato entre os dois lados, não uma cópia do mesmo raciocínio.
 */
const FIXTURE = resolve(__dirname, 'fixtures', 'dia.wbr');

function carregar(): ArrayBuffer {
  const b = readFileSync(FIXTURE);
  return b.buffer.slice(b.byteOffset, b.byteOffset + b.byteLength) as ArrayBuffer;
}

describe('wbr — leitor binário', () => {
  it('reconhece o magic', () => {
    const buf = carregar();
    expect(ehWbr(buf)).toBe(true);
    expect(new DataView(buf).getUint32(0, true)).toBe(MAGIC);
  });

  it('lê o header com contagens coerentes', () => {
    const r = lerWbr(carregar());
    expect(r.versao).toBe(1);
    expect(r.snapshots.length).toBeGreaterThan(0);
    expect(r.precoMax).toBeGreaterThan(r.precoMin);
    expect(r.tsUltimo).toBeGreaterThanOrEqual(r.tsPrimeiro);
  });

  it('as células somam o n_celulas do header', () => {
    const buf = carregar();
    const nCel = new DataView(buf).getUint32(12, true);
    const r = lerWbr(buf);
    const total = r.snapshots.reduce((s, x) => s + x.celulas.length, 0);
    expect(total).toBe(nCel);
  });

  it('cada snapshot tem 10 níveis de cada lado', () => {
    const r = lerWbr(carregar());
    const comCel = r.snapshots.filter((s) => s.celulas.length > 0);
    expect(comCel.length).toBeGreaterThan(0);

    for (const s of comCel.slice(0, 50)) {
      const bids = s.celulas.filter((c) => c.lado === 2).length;
      const asks = s.celulas.filter((c) => c.lado === 1).length;
      expect(bids, 'bids do snapshot').toBe(10);
      expect(asks, 'asks do snapshot').toBe(10);
    }
  });

  it('o mid é finito e está entre bid e ask', () => {
    const r = lerWbr(carregar());
    for (const s of r.snapshots.slice(0, 100)) {
      if (s.celulas.length === 0) continue;
      expect(Number.isFinite(s.mid), 'mid NaN').toBe(true);
      const bids = s.celulas.filter((c) => c.lado === 2).map((c) => c.preco10);
      const asks = s.celulas.filter((c) => c.lado === 1).map((c) => c.preco10);
      if (bids.length && asks.length) {
        const melhorBid = Math.max(...bids) / 10;
        const melhorAsk = Math.min(...asks) / 10;
        expect(melhorAsk).toBeGreaterThanOrEqual(melhorBid);
        expect(s.mid).toBeGreaterThanOrEqual(melhorBid);
        expect(s.mid).toBeLessThanOrEqual(melhorAsk);
      }
    }
  });

  it('preços estão dentro da faixa declarada no header', () => {
    const r = lerWbr(carregar());
    for (const s of r.snapshots.slice(0, 200)) {
      for (const c of s.celulas) {
        expect(c.preco10).toBeGreaterThanOrEqual(r.precoMin);
        expect(c.preco10).toBeLessThanOrEqual(r.precoMax);
      }
    }
  });

  it('o volume lido corresponde ao que o Python gravou', () => {
    // O volume NÃO pode ser zero em todos os níveis: o gerador lê
    // book.volume, que é sempre positivo. Um leitor que troca o offset
    // (lendo preço onde há volume) passa nos outros testes e falha aqui.
    const r = lerWbr(carregar());
    let comVolume = 0;
    let total = 0;
    for (const s of r.snapshots) {
      for (const c of s.celulas) {
        total += 1;
        if (c.volume > 0) comVolume += 1;
      }
    }
    expect(total).toBeGreaterThan(0);
    expect(comVolume / total, 'proporção de células com volume > 0')
      .toBeGreaterThan(0.5);
  });

  it('o volume de uma célula bate com o gravado no arquivo cru', () => {
    // Lê o mesmo byte por um caminho independente do parser e compara.
    const buf = carregar();
    const dv = new DataView(buf);
    const offCel = dv.getUint32(36, true);
    const nSnap = dv.getUint32(8, true);
    const offSnap = dv.getUint32(32, true);

    const r = lerWbr(buf);

    // primeira célula do primeiro snapshot com células
    let i = 0;
    while (i < nSnap && r.snapshots[i].celulas.length === 0) i += 1;
    expect(i).toBeLessThan(nSnap);

    const p = offSnap + i * SNAPSHOT_BYTES;
    const nCel = dv.getUint16(p + 16, true);
    expect(nCel).toBeGreaterThan(0);

    const ladoCru = dv.getUint16(offCel, true);
    const volumeCru = dv.getUint16(offCel + 2, true);
    const precoCru = dv.getInt32(offCel + 4, true);

    const c = r.snapshots[i].celulas[0];
    expect(c.lado).toBe(ladoCru);
    expect(c.volume).toBe(volumeCru);
    expect(c.preco10).toBe(precoCru);
    expect(volumeCru).toBeGreaterThan(0);
  });

  it('recusa magic inválido', () => {
    const buf = new ArrayBuffer(128);
    new Uint8Array(buf).fill(0x58);
    expect(() => lerWbr(buf)).toThrow(/magic/);
  });

  it('recusa versão futura', () => {
    const b = readFileSync(FIXTURE);
    const copia = new Uint8Array(b);
    copia[4] = 99;
    const buf = copia.buffer.slice(copia.byteOffset, copia.byteOffset + copia.length);
    expect(() => lerWbr(buf as ArrayBuffer)).toThrow(/versao/);
  });
});
