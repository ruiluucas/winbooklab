// contrato-campos.ts — normalizacao CAMPO A CAMPO do que vem do core.
//
// POR QUE ISTO EXISTE
//   O renderer nao pode confiar no formato do servidor: campo faltando, null no
//   lugar do objeto, numero como string (JSON do Python serializa Decimal assim)
//   sao todos plausiveis. Normalizar num so lugar deixa o resto do app escrito
//   contra um formato estavel.
//
// ESCOPO: ponte.js morreu — no TS cada arquivo e um modulo ES e estas funcoes
// sao puras (nao guardam estado), entao importam livremente sem registry.
//
// QUEM CHAMA: contrato.ts (montar o `estado`) e buffer.ts (normalizar a ladder).
// Cada funcao devolve valor TIPADO — nunca `undefined` disfarcado de zero.
import type * as T from './tipos'
import { LADO_ASK, LADO_BID } from './tipos'

export { LADO_ASK, LADO_BID } from './tipos'

export const ehObj = (v: unknown): v is Record<string, unknown> =>
  typeof v === 'object' && v !== null

// Number(null) === 0 e Number('') === 0: null/'' viram 0 em vez de "ausente",
// e um preco 0 entra no grafico como se fosse dado. Vazio e ausente, nao zero.
export function num(v: unknown, padrao: number | null = null): number | null {
  if (v === null || v === undefined || v === '') return padrao
  const n = typeof v === 'number' ? v : Number(v)
  return Number.isFinite(n) ? n : padrao
}

// lado pode vir como 'bid'/'ask', 1/2 ou 'B'/'A'. Sempre sai 1=ask, 2=bid.
// 0 = lado invalido (a linha e descartada por quem chamou).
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

// Sem entrada nao ha posicao: devolver um objeto com entrada 0 pintaria uma
// linha de preco zero no grafico.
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

// Texto opcional: '' e ausente viram `padrao`; nunca vira 'undefined'.
export function texto(v: unknown, padrao: string | null = null): string | null {
  if (v === null || v === undefined) return padrao
  const t = String(v).trim()
  return t === '' ? padrao : t
}

// ponte pode vir como boolean (contrato atual), texto (legado) ou ausente.
// Retorna booleano; `false` = não está lendo.
export function ponte(v: unknown, estado: unknown): boolean {
  if (v === true) return true
  if (v === false) return false
  const t = texto(estado != null ? estado : (typeof v === 'string' ? v : null), null)
  return t === 'ligada' || t === 'ligando'
}
