// proto.ts — decodificador Protobuf do canal core → app.
//
// CONTRATO ÚNICO: proto/winbook.proto. O JSON que este arquivo consome
// (`proto/winbook.json`) é GERADO do .proto, nunca escrito à mão.
//
// POR QUE EXISTE
//   Medido em 09/12/2026: o frame JSON médio é 10.605 B, e o app DESCARTA
//   ~87% dele (`contrato.estado` não lê microestrutura, volPorSegundo,
//   coleta, arquivo nem motor). O Protobuf não resolve isso sozinho — o
//   ganho de bytes é só 1,09×. O que ele resolve é CONTRATO: schema
//   versionado, `optional` que distingue `null` de `0`, `sequencia` que
//   detecta gap de frames (hoje o app só percebe `onclose`).
//
// REGRA DE OURO
//   A saída deste módulo é o MESMO shape que `contrato.ts:estado()`.
//   Se divergir, os painéis quebram em silêncio — foi o que aconteceu com
//   `direcao` string vs int no replay.
import * as protobuf from 'protobufjs'
import contratoJson from '../../../proto/winbook.json'
import type * as T from './tipos'

const root = protobuf.Root.fromJSON(contratoJson as protobuf.INamespace)
const Envelope = root.lookupType('winbook.v1.Envelope')

/** Versão que este cliente sabe ler. Recusa envelope com versao maior. */
export const VERSAO_SUPORTADA = 1

export type Decodificado =
  | { tipo: 'estado'; estado: T.EstadoWS; sequencia: number }
  | { tipo: 'outro'; sequencia: number }

/**
 * Decodifica um frame binário. `null` quando não dá para confiar no frame.
 *
 * Nunca lança: um frame corrompido não pode derrubar o canal inteiro. O
 * chamador trata `null` como "descarta e conta", igual ao caminho JSON.
 */
export function decodificar(buf: ArrayBuffer | Uint8Array): Decodificado | null {
  let env: Record<string, unknown>
  try {
    const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf)
    env = Envelope.decode(bytes) as unknown as Record<string, unknown>
  } catch {
    return null
  }

  const versao = Number(env.versao ?? 0)
  if (versao > VERSAO_SUPORTADA) return null

  // int64 chega como Long do protobufjs; converter para number é seguro
  // para sequência e epoch em segundos (bem abaixo de 2^53).
  const sequencia = Number(env.sequencia ?? 0)

  const corpo = env.estado as Record<string, unknown> | undefined
  if (!corpo || Object.keys(corpo).length === 0) {
    return { tipo: 'outro', sequencia }
  }
  return { tipo: 'estado', estado: paraEstado(corpo), sequencia }
}

/** décimos → pontos. O inverse exato de `_d()` do lado Python. */
function pts(v: unknown): number | null {
  if (v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n / 10 : null
}

/** `optional` ausente = não sei. O protobufjs omite a chave quando não set. */
function optNum(v: unknown): number | null {
  if (v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

/**
 * Converte `Estado` do proto para o shape que os painéis já consomem.
 *
 * Cada campo espelha `contrato.ts:estado()`. Onde o JSON usava `null`, o
 * proto usa ausência — e é por isso que `optional` importa: `0.0` medido e
 * "não medido" são coisas diferentes, e aqui elas continuam diferentes.
 */
function paraEstado(d: Record<string, unknown>): T.EstadoWS {
  const ladder: T.Ladder = Array.isArray(d.ladder)
    ? (d.ladder as Array<Record<string, unknown>>).map((n) => [
        Number(n.lado) === 1 ? 1 : 2, Number(n.preco) / 10, Number(n.volume),
      ] as T.Celula)
    : []

  const zonas = Array.isArray(d.zonas)
    ? (d.zonas as Array<Record<string, unknown>>).map((z) => [
        Number(z.lo) / 10, Number(z.hi) / 10,
      ] as [number, number])
    : []

  const trades = Array.isArray(d.trades)
    ? (d.trades as Array<Record<string, unknown>>).map((t) => ({
        entrada: Number(t.entrada) / 10,
        saida: Number(t.saida) / 10,
        direcao: Number(t.direcao),
        bruto: Number(t.bruto) / 10,
        pnl: Number(t.pnl) / 10,
        motivo: String(t.motivo ?? ''),
        abre: Number(t.abre),
        fecha: Number(t.fecha),
        dur: Number(t.dur),
      }))
    : []

  const pos = d.posicao as Record<string, unknown> | undefined
  const st = (d.stats ?? {}) as Record<string, unknown>
  const vol = Array.isArray(d.vol_por_segundo)
    ? (d.vol_por_segundo as Array<Record<string, unknown>>).map((v) => [
        Number(v.epoch_s),
        Number(v.compra_decimos) / 10,
        Number(v.venda_decimos) / 10,
      ] as [number, number, number])
    : null

  return {
    ts: Number(d.ts ?? 0),
    mid: optNum(d.mid),
    ladder,
    zonas,
    pernadas: Number(d.pernadas ?? 0),
    alvo: optNum(d.alvo),
    stop: optNum(d.stop),
    posicao: pos
      ? {
          direcao: Number(pos.direcao),
          entrada: pts(pos.entrada) ?? 0,
          alvoPreco: pts(pos.alvo),
          stopPreco: pts(pos.stop),
        }
      : null,
    trades,
    stats: {
      n: Number(st.n ?? 0),
      total: Number(st.total ?? 0),
      mediana: optNum(st.mediana) ?? 0,
      acerto: optNum(st.acerto) ?? 0,
    },
    sigma: optNum(d.sigma),
    ativo: d.ativo === true,
    modo: String(d.modo ?? 'paper').toLowerCase(),
    ponte: d.ponte === true,
    ponteErro: (d.ponte_erro as string) ?? null,
    volAgressivo: {
      compra: Number(d.vol_agressivo_compra ?? 0),
      venda: Number(d.vol_agressivo_venda ?? 0),
    },
    volPorSegundo: vol,
    coleta: (d.coleta ?? null) as T.EstadoWS['coleta'],
    arquivo: (d.arquivo ?? null) as T.EstadoWS['arquivo'],
  }
}
