// cliente-queda.ts — o que fazer quando a conexao cai.
//
// Separado de cliente-ws.ts so por tamanho: a regra de um arquivo por conceito
// nao muda, e a "queda" tem regra propria — se o app mandou encerrar, nao se
// reconecta nunca mais; se o core caiu sozinho, agenda com backoff.
import type { PoliticaReconexao } from './politica'

// O que o ClienteWS expoe para a queda.
export interface AlvoQueda {
  parado: boolean
  ws: unknown
  timer: ReturnType<typeof setTimeout> | null
  pol: PoliticaReconexao
  onLog(linha: string): void
  onEstado(estado: 'desconectado'): void
  conectar(): void
}

export function tratarQueda(c: AlvoQueda, ev: { code?: number } | null): void {
  c.ws = null
  // encerrar() fecha o socket de proposito: nao e queda, e saida.
  if (c.parado) { c.onEstado('desconectado'); return }
  c.onLog(`conexao caiu${ev && ev.code ? ' (' + ev.code + ')' : ''}`)
  c.onEstado('desconectado')
  agendar(c)
}

// Agenda a proxima tentativa com a espera do backoff. `parado` e re-checado no
// disparo: entre agendar e disparar pode chegar um encerrar().
export function agendar(c: AlvoQueda): void {
  if (c.parado) return
  const espera = c.pol.proxima()
  c.onLog(`reconectando em ${espera} ms (tentativa ${c.pol.tentativas})`)
  if (c.timer) clearTimeout(c.timer)
  c.timer = setTimeout(() => {
    c.timer = null
    if (!c.parado) c.conectar()
  }, espera)
}
