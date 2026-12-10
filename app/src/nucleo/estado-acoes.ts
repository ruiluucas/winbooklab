

import { AgregadorCandles } from './candles'
import { BufferColunas, type Coluna } from './buffer'
import { SUJO_TUDO, type EstadoLocal, type Sujo } from './estado-tipos'

export function trocarTimeframe(estado: EstadoLocal, bucketSeg: number): EstadoLocal {
  const candles = new AgregadorCandles(bucketSeg, 6000)
  candles.reconstruir(estado.raw)
  const sujo: Sujo = { ...estado.sujo, chart: true }
  return { ...estado, candles, sujo }
}

export function redimensionarBuffer(estado: EstadoLocal, capacidade: number): EstadoLocal {
  if (estado.buffer.capacidade === capacidade) return estado
  const antigo: Coluna[] = []
  for (let i = 0; i < estado.buffer.tamanho; i++) {
    const c = estado.buffer.em(i)
    if (c) antigo.push(c)
  }
  const buffer = new BufferColunas(capacidade)
  for (const c of antigo) {

    buffer.push({ ts: c.ts, mid: c.mid, ladder: c.celulas })
  }
  return { ...estado, buffer }
}

export function colunasDaJanela(estado: EstadoLocal, minutos: number): number {
  const b = estado.buffer
  if (b.tamanho < 2) return b.tamanho
  const a = b.em(0)
  const z = b.em(b.tamanho - 1)
  if (!a || !z) return b.tamanho
  const span = z.ts - a.ts
  if (!(span > 0)) return b.tamanho
  const porSeg = (b.tamanho - 1) / span
  const alvo = Math.max(2, Math.round(minutos * 60 * porSeg))
  return Math.min(b.tamanho, alvo)
}

export function limparDados(estado: EstadoLocal): EstadoLocal {
  const buffer = estado.buffer.clone()
  buffer.limpar()
  const candles = estado.candles.clone()
  candles.limpar()
  return { ...estado, buffer, candles, raw: [], atual: null, trades: [], sujo: SUJO_TUDO() }
}
