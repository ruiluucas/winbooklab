

import type * as T from './tipos'
import { LADO_ASK, LADO_BID } from './tipos'

export { LADO_ASK, LADO_BID } from './tipos'

export const ehObj = (v: unknown): v is Record<string, unknown> =>
  typeof v === 'object' && v !== null

export function num(v: unknown, padrao: number | null = null): number | null {
  if (v === null || v === undefined || v === '') return padrao
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : padrao
}

export function lado(v: unknown): T.LadoMT5 | 0 {
  if (v === 2 || v === 'bid' || v === 'B' || v === 'b' || v === 'compra') return LADO_BID
  if (v === 1 || v === 'ask' || v === 'A' || v === 'a' || v === 'venda') return LADO_ASK
  return 0
}

export function stats(s: unknown): T.Stats {
  const o = ehObj(s) ? s : {}
  return {
    n: num(o.n, 0) as number,
    total: num(o.total, 0) as number,
    mediana: num(o.mediana, 0) as number,
    acerto: num(o.acerto, 0) as number,
  }
}

export function posicao(p: unknown): T.Posicao | null {
  if (!ehObj(p)) return null
  const entrada = num(p.entrada)
  if (entrada === null) return null
  return {
    entrada,
    direcao: num(p.direcao, 0) as number,
    alvoPreco: num(p.alvoPreco),
    stopPreco: num(p.stopPreco),
  }
}

export function texto(v: unknown, padrao: string | null = null): string | null {
  if (v === null || v === undefined) return padrao
  const t = String(v).trim()
  return t === '' ? padrao : t
}

export function ponte(v: unknown, estado: unknown): boolean {
  if (v === true) return true
  if (v === false) return false
  const t = texto(estado != null ? estado : (typeof v === 'string' ? v : null), null)
  return t === 'ligada' || t === 'ligando'
}
