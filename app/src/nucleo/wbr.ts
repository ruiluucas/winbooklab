/** Leitor do formato `.wbr` (winbook replay binário).
 *
 * O arquivo é lido como `ArrayBuffer` e as seções são VIEWS tipadas sobre
 * ele — nenhum parse de texto. Um dia de 08/12 (23.346 snapshots, 466.920
 * células) vira 4,2 MB de buffer em vez de 10,2 MB de JSON para parsear.
 *
 * O layout está documentado em `core/python/winbookcore/replay/formato.py`.
 * Se mudar lá, mude aqui; os dois lados têm teste de contrato.
 */

export const MAGIC = 0x5752424b;   // "WRBK"
export const VERSAO = 1;

const HEADER_BYTES = 72;
const SNAPSHOT_BYTES = 28;
const CELULA_BYTES = 8;

export interface Celula {
  lado: number;
  preco10: number;
  volume: number;
}

export interface SnapshotWbr {
  ts: number;
  mid: number;
  compra: number;
  venda: number;
  celulas: Celula[];
}

export interface TradeWbr {
  entrada: number;
  saida: number;
  direcao: number;
  pnl: number;
  risco: number;
  abre: number;
  fecha: number;
  dur: number;
  ordem: number;
  motivo: string;
}

export interface PerfilWbr {
  ts: number;
  poc: number;
  hvn: number[];
  lvn: number[];
}

export interface ReplayWbr {
  versao: number;
  snapshots: SnapshotWbr[];
  trades: TradeWbr[];
  perfil: PerfilWbr[];
  precoMin: number;
  precoMax: number;
  tsPrimeiro: number;
  tsUltimo: number;
}

export function ehWbr(cabecalho: ArrayBuffer): boolean {
  if (cabecalho.byteLength < 4) return false;
  return new DataView(cabecalho).getUint32(0, true) === MAGIC;
}

export function lerWbr(buffer: ArrayBuffer): ReplayWbr {
  if (buffer.byteLength < HEADER_BYTES) {
    throw new Error(`wbr: ${buffer.byteLength} bytes, menor que o header`);
  }

  const dv = new DataView(buffer);

  // HEADER (offsets fixos — ver formato.py)
  const magic = dv.getUint32(0, true);
  const versao = dv.getUint16(4, true);
  if (magic !== MAGIC) throw new Error(`wbr: magic ${magic.toString(16)}`);
  if (versao !== VERSAO) throw new Error(`wbr: versao ${versao} nao suportada`);

  const nSnap = dv.getUint32(8, true);
  const nCel = dv.getUint32(12, true);
  const nTrade = dv.getUint32(16, true);
  const nPerfil = dv.getUint32(20, true);
  const precoMin = dv.getInt32(24, true);
  const precoMax = dv.getInt32(28, true);
  const offSnap = dv.getUint32(32, true);
  const offCel = dv.getUint32(36, true);
  const tsPrimeiro = dv.getFloat64(40, true);
  const tsUltimo = dv.getFloat64(48, true);
  const offTrade = dv.getUint32(56, true);
  const offPerfil = dv.getUint32(60, true);

  // SNAPSHOTS: views por campo (stride 28)
  const snapshots: SnapshotWbr[] = new Array(nSnap);
  const contagem = new Uint16Array(nSnap);
  for (let i = 0; i < nSnap; i += 1) {
    const p = offSnap + i * SNAPSHOT_BYTES;
    snapshots[i] = {
      ts: dv.getFloat64(p, true),
      mid: dv.getFloat64(p + 8, true),
      compra: dv.getFloat32(p + 20, true),
      venda: dv.getFloat32(p + 24, true),
      celulas: [],
    };
    contagem[i] = dv.getUint16(p + 16, true);
  }

  // CELULAS: 8 B cada — u16 lado, u16 volume, i32 preco10
  let pos = offCel;
  for (let i = 0; i < nSnap; i += 1) {
    const n = contagem[i];
    const alvo = snapshots[i].celulas;
    for (let c = 0; c < n; c += 1) {
      alvo.push({
        lado: dv.getUint16(pos, true),
        volume: dv.getUint16(pos + 2, true),
        preco10: dv.getInt32(pos + 4, true),
      });
      pos += CELULA_BYTES;
    }
  }

  if (nCel > 0 && pos !== offCel + nCel * CELULA_BYTES) {
    throw new Error(
      `wbr: celulas desalinhadas (${pos} != ${offCel + nCel * CELULA_BYTES})`,
    );
  }

  // TRADES: 44 B fixo + u32 tamanho + motivo UTF-8
  const trades: TradeWbr[] = [];
  pos = offTrade;
  const dec = new TextDecoder('utf-8');
  for (let i = 0; i < nTrade; i += 1) {
    const t: TradeWbr = {
      entrada: dv.getInt32(pos, true),
      saida: dv.getInt32(pos + 4, true),
      direcao: dv.getInt32(pos + 8, true),
      pnl: dv.getInt32(pos + 12, true),
      risco: dv.getInt32(pos + 16, true),
      abre: Number(dv.getBigInt64(pos + 20, true)),
      fecha: Number(dv.getBigInt64(pos + 28, true)),
      dur: dv.getUint32(pos + 36, true),
      ordem: dv.getUint32(pos + 40, true),
      motivo: '',
    };
    pos += 44;
    const tam = dv.getUint32(pos, true);
    pos += 4;
    t.motivo = dec.decode(new Uint8Array(buffer, pos, tam));
    pos += tam;
    trades.push(t);
  }

  // PERFIL: 16 B fixo + array i32 de hvn + array i32 de lvn
  const perfil: PerfilWbr[] = [];
  pos = offPerfil;
  for (let i = 0; i < nPerfil; i += 1) {
    const ts = Number(dv.getBigInt64(pos, true));
    const poc = dv.getInt32(pos + 8, true);
    const nHvn = dv.getUint16(pos + 12, true);
    const nLvn = dv.getUint16(pos + 14, true);
    pos += 16;

    const hvn: number[] = [];
    for (let k = 0; k < nHvn; k += 1) {
      hvn.push(dv.getInt32(pos, true));
      pos += 4;
    }
    const lvn: number[] = [];
    for (let k = 0; k < nLvn; k += 1) {
      lvn.push(dv.getInt32(pos, true));
      pos += 4;
    }
    perfil.push({ ts, poc, hvn, lvn });
  }

  return {
    versao, snapshots, trades, perfil,
    precoMin, precoMax, tsPrimeiro, tsUltimo,
  };
}
