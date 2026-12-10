

import type * as T from './tipos'
import { winbook } from './gerado/winbook'

// Código GERADO de proto/winbook.proto por `pbjs -t static-module`.
// Substitui `protobuf.Root.fromJSON(winbook.json)`, que usava `new Function`
// e era bloqueado pela CSP (`script-src 'self'`): o app abria em branco com
// "Evaluating a string as JavaScript violates Content Security Policy".
// O static-module não gera código em runtime; só lê/escreve bytes.
const Envelope = winbook.v1.Envelope

export const VERSAO_SUPORTADA = 1

export type Decodificado =
  | { tipo: 'estado'; estado: T.EstadoWS; sequencia: number }
  | { tipo: 'outro'; sequencia: number }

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

  const sequencia = Number(env.sequencia ?? 0)

  const corpo = env.estado as Record<string, unknown> | undefined
  if (!corpo || Object.keys(corpo).length === 0) {
    return { tipo: 'outro', sequencia }
  }
  return { tipo: 'estado', estado: paraEstado(corpo), sequencia }
}

function pts(v: unknown): number | null {
  if (v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n / 10 : null
}

function optNum(v: unknown): number | null {
  if (v === null || v === undefined) return null
  const n = Number(v)
  return Number.isFinite(n) ? n : null
}

function ehColeta(v: unknown): T.EstadoWS['coleta'] {
  if (!v || typeof v !== 'object') return null
  const c = v as Record<string, unknown>
  // Construtor protobuf põe os campos no protótipo: `'ticks' in c` é falso.
  // O que vale é o valor — número > 0 em qualquer contador publicado.
  const n = (x: unknown) => (typeof x === 'number' && Number.isFinite(x) ? x : 0)
  const temDado = n(c.ticks) > 0 || n(c.snapshots) > 0
    || n(c.n_tick) > 0 || n(c.n_snap) > 0
    || n(c.rtt_p50_ms) > 0
  return temDado ? (v as T.EstadoWS['coleta']) : null
}

function ehArquivo(v: unknown): T.EstadoWS['arquivo'] {
  if (!v || typeof v !== 'object') return null
  const a = v as Record<string, unknown>
  const temDado = Number(a.linhas) > 0 || Number(a.mb) > 0
    || (typeof a.caminho === 'string' && a.caminho.length > 0)
  return temDado ? (v as T.EstadoWS['arquivo']) : null
}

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
    coleta: ehColeta(d.coleta),
    arquivo: ehArquivo(d.arquivo),
  }
}
