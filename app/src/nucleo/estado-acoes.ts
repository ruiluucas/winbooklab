// estado-acoes.ts — as operacoes que mexem no estado FORA do push do WS.
//
// Trocar timeframe, redimensionar o anel, medir a janela e zerar os dados. Todas
// devolvem estado novo (nunca mutam o recebido): o store compara por identidade
// para decidir o que o React repinta.
import { AgregadorCandles } from './candles'
import { BufferColunas, type Coluna } from './buffer'
import { SUJO_TUDO, type EstadoLocal, type Sujo } from './estado-tipos'

// Troca o bucket dos candles e reconstroi do historico cru. O estado RECEBE o
// agregador novo (o antigo pode estar sendo lido pelo grafico).
export function trocarTimeframe(estado: EstadoLocal, bucketSeg: number): EstadoLocal {
  const candles = new AgregadorCandles(bucketSeg, 6000)
  candles.reconstruir(estado.raw)
  const sujo: Sujo = { ...estado.sujo, chart: true }
  return { ...estado, candles, sujo }
}

// Troca a capacidade do ring (configuracao). Perde o que exceder.
export function redimensionarBuffer(estado: EstadoLocal, capacidade: number): EstadoLocal {
  if (estado.buffer.capacidade === capacidade) return estado
  const antigo: Coluna[] = []
  for (let i = 0; i < estado.buffer.tamanho; i++) {
    const c = estado.buffer.em(i)
    if (c) antigo.push(c)
  }
  const buffer = new BufferColunas(capacidade)
  for (const c of antigo) {
    // reinserindo cru: o ring nao tem "replay de estado", entao reconstruimos
    buffer.push({ ts: c.ts, mid: c.mid, ladder: c.celulas })
  }
  return { ...estado, buffer }
}

// Quantas colunas cabem numa janela de N minutos, na cadencia observada.
// Sem query: sai da diferenca de ts entre a primeira e a ultima coluna.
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

// Dados zerados; conexao e contadores ficam (a sessao continua viva).
// Os agregadores sao clonados antes de limpar: mutar os originais apagaria a
// serie que o grafico ainda esta desenhando.
export function limparDados(estado: EstadoLocal): EstadoLocal {
  const buffer = estado.buffer.clone()
  buffer.limpar()
  const candles = estado.candles.clone()
  candles.limpar()
  return { ...estado, buffer, candles, raw: [], atual: null, trades: [], sujo: SUJO_TUDO() }
}
