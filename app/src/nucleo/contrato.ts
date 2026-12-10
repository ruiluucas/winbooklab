

import type * as T from './tipos'
import { ehObj, num, ponte, posicao, stats, texto } from './contrato-campos'
import { ladder, trades, zonas } from './contrato-lista'

export {
  LADO_ASK, LADO_BID, ehObj, lado, num, ponte, posicao, stats, texto,
} from './contrato-campos'
export { ladder, mids, trade, trades, zonas } from './contrato-lista'

export function estado(msg: unknown): T.EstadoWS | null {
  if (!ehObj(msg)) return null
  const d = ehObj(msg.dados) ? msg.dados : msg
  const ts = num(d.ts)
  if (ts === null) return null
  const vol = d.volAgressivo
  return {
    ts,
    mid: num(d.mid),
    ladder: ladder(d.ladder),
    zonas: zonas(d.zonas),
    pernadas: num(d.pernadas, 0) as number,
    alvo: num(d.alvo),
    stop: num(d.stop),
    posicao: posicao(d.posicao),
    trades: trades(d.trades),
    stats: stats(d.stats),
    sigma: num(d.sigma),

    ativo: d.ativo === true,
    modo: (texto(d.modo, 'paper') as string).toLowerCase(),
    ponte: ponte(d.ponte, d.ponte_estado),
    ponteErro: texto(d.ponte_erro, null),

    volAgressivo: ehObj(vol)
      ? { compra: num(vol.compra, 0) as number, venda: num(vol.venda, 0) as number }
      : null,

    volPorSegundo: volPorSegundo(d.volPorSegundo),

    coleta: coleta(d.coleta),
    arquivo: arquivo(d.arquivo),
  }
}

function volPorSegundo(v: unknown): Array<[number, number, number]> | null {
  if (!Array.isArray(v)) return null
  const out: Array<[number, number, number]> = []
  for (const item of v) {
    if (!Array.isArray(item) || item.length < 3) continue
    const s = num(item[0])
    const c = num(item[1])
    const vd = num(item[2])
    if (s === null || c === null || vd === null) continue

    const decimais = !Number.isInteger(c) || !Number.isInteger(vd)
    out.push(decimais ? [s, c, vd] : [s, c / 10, vd / 10])
  }
  return out
}

function coleta(v: unknown): T.Coleta | null {
  if (!ehObj(v)) return null
  return {
    n_snap: num(v.n_snap, 0) as number,
    n_tick: num(v.n_tick, 0) as number,
    n_reconexao: num(v.n_reconexao, 0) as number,
    lat_med: num(v.lat_med, 0) as number,
    lat_p95: num(v.lat_p95, 0) as number,
    uptime: num(v.uptime, 0) as number,

    tick_ok: typeof v.tick_ok === 'boolean' ? v.tick_ok : undefined,
    book_ok: typeof v.book_ok === 'boolean' ? v.book_ok : undefined,
    idade_tick_s: num(v.idade_tick_s),
    idade_book_s: num(v.idade_book_s),
    erros: Array.isArray(v.erros) ? v.erros.filter((x) => typeof x === 'string') : [],
  }
}

function arquivo(v: unknown): T.Arquivo | null {
  if (!ehObj(v)) return null
  const g = ehObj(v.gravados) ? (v.gravados as Record<string, unknown>) : {}
  const gravados: Record<string, number> = {}
  for (const k of Object.keys(g)) {
    const n = num(g[k])
    if (n !== null) gravados[k] = n
  }
  return {
    buffer: num(v.buffer, 0) as number,
    decisoes: num(v.decisoes, 0) as number,
    descartados: num(v.descartados, 0) as number,
    gravados,
    erro: texto(v.erro, null),
    conectado: v.conectado === true,
  }
}

export function envelope(bruto: unknown): T.EnvelopeWS | null {
  let m: unknown = bruto
  if (typeof bruto === 'string') {
    try { m = JSON.parse(bruto) } catch { return null }
  }
  if (!ehObj(m)) return null
  if (m.tipo !== 'estado') return null
  const dados = estado(m)
  if (!dados) return null

  return { tipo: 'estado', dados, bruto: ehObj(m.dados) ? m.dados : m }
}
