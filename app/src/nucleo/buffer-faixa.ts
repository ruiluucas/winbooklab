

import type { EstadoWS } from './tipos'
import { ladder as normalizarLadder } from './contrato'
import type { EntradaBuffer, Ring } from './buffer-anel'

export function faixaPrecos(b: Ring, quantas: number): { lo: number; hi: number } | null {
  const n = Math.min(b.tamanho, Math.max(1, quantas))
  let lo = Infinity, hi = -Infinity
  for (let i = b.tamanho - n; i < b.tamanho; i++) {
    const c = b.em(i)
    if (!c) continue
    for (const [, p] of c.celulas) {
      if (p < lo) lo = p
      if (p > hi) hi = p
    }
  }

  if (!(lo < hi)) return null
  return { lo, hi }
}

export function deEstado(e: EstadoWS): EntradaBuffer {
  return {
    ts: e.ts,
    mid: e.mid,
    ladder: normalizarLadder(e.ladder),
    volAgressivo: e.volAgressivo || null,
    volPorSegundo: e.volPorSegundo || null,
  }
}
