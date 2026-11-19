// contrato-lista.ts — as funcoes do contrato que recebem LISTA do servidor.
//
// Separadas de contrato-campos.ts porque lista tem outra regra: um item quebrado
// e PULADO, nunca derruba o resto. O core manda ladder/zonas/trades no mesmo
// frame do ts; um unico nivel com volume null nao pode apagar o book inteiro.
import type * as T from './tipos'
import { ehObj, lado, num } from './contrato-campos'

// ladder: [[lado, preco, volume], ...] normalizado. Ordem preservada (o
// servidor decide a ordem; o cliente so desenha).
export function ladder(bruto: unknown): T.Ladder {
  if (!Array.isArray(bruto)) return []
  const saida: T.Ladder = []
  for (const item of bruto) {
    if (!Array.isArray(item) || item.length < 3) continue
    const l = lado(item[0])
    const p = num(item[1])
    const v = num(item[2])
    if (!l || p === null || v === null) continue
    saida.push([l, p, v])
  }
  return saida
}

// Zona e faixa [lo, hi]: valor invertido do servidor e corrigido, nao descartado.
export function zonas(bruto: unknown): T.Zona[] {
  if (!Array.isArray(bruto)) return []
  const saida: T.Zona[] = []
  for (const z of bruto) {
    if (!Array.isArray(z) || z.length < 2) continue
    const lo = num(z[0])
    const hi = num(z[1])
    if (lo === null || hi === null) continue
    saida.push(lo <= hi ? [lo, hi] : [hi, lo])
  }
  return saida
}

// Lista de mid (troca de timeframe). null e buraco, nao zero.
export function mids(bruto: unknown): number[] {
  if (!Array.isArray(bruto)) return []
  const saida: number[] = []
  for (const m of bruto) {
    const n = num(m)
    if (n !== null) saida.push(n)
  }
  return saida
}

export function trade(t: unknown): T.Trade | null {
  if (!ehObj(t)) return null
  return {
    entrada: num(t.entrada),
    saida: num(t.saida),
    pnl: num(t.pnl),
    motivo: t.motivo == null ? '' : String(t.motivo),
    dur: num(t.dur),
  }
}

// `trades` pode vir como lista com lixo no meio: item nao-objeto vira null e sai.
export function trades(bruto: unknown): T.Trade[] {
  if (!Array.isArray(bruto)) return []
  const saida: T.Trade[] = []
  for (const t of bruto) {
    if (!ehObj(t)) continue
    saida.push({
      entrada: num(t.entrada),
      saida: num(t.saida),
      pnl: num(t.pnl),
      motivo: t.motivo == null ? '' : String(t.motivo),
      dur: num(t.dur),
    })
  }
  return saida
}
