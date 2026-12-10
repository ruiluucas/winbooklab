

import { envelope } from './contrato'
import { derivar } from './operacao'
import { SUJO_TUDO, type EstadoLocal, type ResultadoAplicar, type Sujo } from './estado-tipos'

export { estadoInicial, type EstadoLocal, type ResultadoAplicar, type Sujo } from './estado-tipos'
export { colunasDaJanela, limparDados, redimensionarBuffer, trocarTimeframe } from './estado-acoes'
export type { Candle } from './candles'

const RAW_MAX = 20000

export function aplicar(
  estado: EstadoLocal,
  frame: unknown,
  agora: number = Date.now(),
): ResultadoAplicar {
  const env = envelope(frame)
  if (!env) return { estado, sujo: { ...estado.sujo }, descartado: true }
  const e = env.dados
  const bruto = env.bruto ?? {}

  const mid = e.mid
  const candles = estado.candles.clone()
  const ponto = mid !== null ? candles.push(e.ts, mid) : null
  const raw = estado.raw.slice()
  if (mid !== null) {
    raw.push([e.ts, mid])
    if (raw.length > RAW_MAX) raw.splice(0, raw.length - RAW_MAX)
  }

  const buffer = estado.buffer.clone()
  buffer.push({ ts: e.ts, mid, ladder: e.ladder, volAgressivo: e.volAgressivo })

  const memoria = estado.memoriaOperacao ? { ...estado.memoriaOperacao } : null
  const operacao = derivar(e, agora, memoria)

  const sujo: Sujo = SUJO_TUDO()
  sujo.chart = !!ponto || estado.sujo.chart

  return {
    estado: {
      ...estado,
      recebidas: estado.recebidas + 1,
      ultimaMensagem: agora,
      candles,
      buffer,
      raw,
      atual: e,
      posicao: e.posicao,
      stats: e.stats,
      zonas: e.zonas,
      pernadas: e.pernadas,
      alvo: e.alvo,
      stop: e.stop,
      sigma: e.sigma,
      trades: e.trades.length ? e.trades : estado.trades,

      modo: 'modo' in bruto ? e.modo : estado.modo,
      memoriaOperacao: memoria,
      sessao: e.ponte === true && e.ativo ? 'ligada' : 'parada',
      operacao,
      sujo,
    },
    sujo: { ...sujo },
    descartado: false,
  }
}
