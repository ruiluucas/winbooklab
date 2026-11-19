// estado.ts — estado local do cliente, mantido pelo push do WebSocket.
//
// REGRA DO DESENHO
//   O WebSocket chega a 10x/s. Nada de mexer no DOM dentro do onmessage: aqui so
//   se atualiza dado (barato) e se marca o que mudou (`sujo`). Quem pinta e o
//   laço de animação, no ritmo configurado.
//
// ESTE ARQUIVO E PURO DE PROPOSITO
//   No vanilla era um singleton (`Estado.aplicar(msg)`). Aqui `aplicar` recebe o
//   estado e devolve `{ estado, sujo, descartado }` — quem guarda e o store
//   (zustand, agente do store). Sem singleton nao ha como um teste vazar estado
//   para o outro, nem como dois paineis verem objetos diferentes.
//
//   `sujo` fala o que precisa ser REPINTADO; o estado so carrega dado.
import { envelope } from './contrato'
import { derivar } from './operacao'
import { SUJO_TUDO, type EstadoLocal, type ResultadoAplicar, type Sujo } from './estado-tipos'

export { estadoInicial, type EstadoLocal, type ResultadoAplicar, type Sujo } from './estado-tipos'
export { colunasDaJanela, limparDados, redimensionarBuffer, trocarTimeframe } from './estado-acoes'
export type { Candle } from './candles'

const RAW_MAX = 20000

// Aplica um frame cru do WS. Devolve o estado novo + o que ficou sujo.
// Frame invalido devolve o MESMO estado e `descartado: true` (nem suja tela).
// O estado recebido NUNCA e mutado: quem guarda e o store. Por isso o anel e o
// agregador sao clonados e recebem o push na copia — os dois mutam no lugar.
export function aplicar(
  estado: EstadoLocal,
  frame: unknown,
  agora: number = Date.now(),
): ResultadoAplicar {
  const env = envelope(frame)
  if (!env) return { estado, sujo: { ...estado.sujo }, descartado: true }
  const e = env.dados
  const bruto = env.bruto ?? {}

  // mid ausente (null, '' ou lixo) NAO vira ponto: um ponto nulo entra no
  // grafico como zero — a armadilha do Number(null) === 0. E nao pode acender
  // um `chart` que ja estava limpo.
  const mid = e.mid
  const candles = estado.candles.clone()
  const ponto = mid !== null ? candles.push(e.ts, mid) : null
  const raw = estado.raw.slice()
  if (mid !== null) {
    raw.push([e.ts, mid])
    if (raw.length > RAW_MAX) raw.splice(0, raw.length - RAW_MAX)
  }

  // `push` devolve false quando o ts e atrasado (conta em `descartes`); ts
  // repetido atualiza a ultima coluna em vez de duplicar.
  const buffer = estado.buffer.clone()
  buffer.push({ ts: e.ts, mid, ladder: e.ladder, volAgressivo: e.volAgressivo })

  // A memoria e mutada por `derivar`; copiar antes mantem a promessa de funcao
  // pura — o estado recebido nunca muda.
  const memoria = estado.memoriaOperacao ? { ...estado.memoriaOperacao } : null
  const operacao = derivar(e, agora, memoria)

  // `chart` so fica sujo quando ha ponto novo ou pintura pendente: marcar
  // sempre faria o grafico redesenhar a cada frame sem nada novo.
  const sujo: Sujo = SUJO_TUDO()
  sujo.chart = !!ponto || estado.sujo.chart

  // O estado da sessão é o que o CORE diz (ponte + ativo), não dedução do app:
  // ponta ligada sem regra autorizada não é sessão ligada.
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
      // O contrato normaliza `modo` para 'paper' quando o campo falta, entao um
      // push que nao fala de modo NAO derruba um 'real' ja confirmado. O 10 Hz
      // manda o campo sempre; quem omite e mensagem parcial (reconexao, resumo).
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
