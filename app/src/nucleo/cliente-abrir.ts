

import type { EstadoConexao } from './politica'
import type { ConstrutorSocket, SocketMinimo } from './socket'

export const mensagemDe = (e: unknown): string =>
  e && typeof e === 'object' && 'message' in e
    ? String((e as { message: unknown }).message)
    : String(e)

export interface AlvoAbrir {
  WS: ConstrutorSocket | null
  url: string
  onLog(linha: string): void

  muda: (estado: EstadoConexao) => void
  agendar(): void
}

export function abrirSocket(c: AlvoAbrir): SocketMinimo | null {
  if (!c.WS) {
    c.muda('desconectado')
    c.onLog('WebSocket indisponivel neste runtime')
    return null
  }
  c.muda('conectando')
  try {
    return new c.WS(c.url)
  } catch (e) {
    c.onLog('falha ao abrir: ' + mensagemDe(e))
    c.agendar()
    return null
  }
}
