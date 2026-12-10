

import type { Celula, VolAgressivo } from './tipos'
import { ladder as normalizarLadder, num } from './contrato'

export interface Coluna {
  ts: number
  mid: number | null
  celulas: Celula[]
  compra: number
  venda: number
}

export interface EntradaBuffer {
  ts: number
  mid?: number | null
  ladder?: readonly unknown[]
  volAgressivo?: VolAgressivo | null

  volPorSegundo?: Array<[number, number, number]> | null
}

export interface Ring {
  capacidade: number
  cols: (Coluna | undefined)[]
  inicio: number
  total: number
  descartes: number
  tsUltimo: number
  tamanho: number
  em(i: number): Coluna | null
  ultima(): Coluna | null
}

export function inserir(b: Ring, e: EntradaBuffer): boolean {
  if (!e || !Number.isFinite(e.ts)) return false
  if (e.ts === b.tsUltimo) {
    const u = b.ultima()
    if (u) { escreveColuna(u, e); return true }
  }
  if (e.ts < b.tsUltimo) {
    b.descartes++
    return false
  }

  if (b.total >= b.capacidade) {
    b.cols[b.inicio] = nova(e)
    b.inicio = (b.inicio + 1) % b.capacidade
  } else {
    b.cols[(b.inicio + b.total) % b.capacidade] = nova(e)
  }
  b.total++
  b.tsUltimo = e.ts
  return true
}

function nova(e: EntradaBuffer): Coluna {
  const col: Coluna = { ts: e.ts, mid: null, celulas: [], compra: 0, venda: 0 }
  escreveColuna(col, e)
  return col
}

export function escreveColuna(col: Coluna, e: EntradaBuffer): void {
  const cel: Celula[] = []
  for (const [l, p, v] of normalizarLadder(e.ladder)) {
    if (v > 0) cel.push([l, p, v])
  }
  col.ts = e.ts
  col.mid = num(e.mid)
  col.celulas = cel

  if (e.volPorSegundo && e.volPorSegundo.length) {
    const seg = Math.floor(e.ts)

    let lo = 0
    let hi = e.volPorSegundo.length - 1
    let achou: [number, number, number] | null = null
    while (lo <= hi) {
      const mid = (lo + hi) >> 1
      const [s] = e.volPorSegundo[mid]
      if (s === seg) { achou = e.volPorSegundo[mid]; break }
      if (s < seg) lo = mid + 1
      else hi = mid - 1
    }

    col.compra = achou ? num(achou[1], 0) as number : 0
    col.venda = achou ? num(achou[2], 0) as number : 0
  } else if (e.volAgressivo) {
    col.compra = num(e.volAgressivo.compra, 0) as number
    col.venda = num(e.volAgressivo.venda, 0) as number
  }
}
