// socket.ts — o contrato minimo do WebSocket e as opcoes do cliente.
//
// POR QUE UM TIPO PROPRIO (E NAO `WebSocket`)
//   O ClienteWS so usa readyState/onopen/onmessage/onerror/onclose/send/close.
//   Tipar por esse subconjunto permite injetar um socket falso no teste (sem
//   servidor) e nao amarra o nucleo ao DOM lib nem ao global do node.
import type { PoliticaReconexao, EstadoConexao } from './politica'

export type { EstadoConexao } from './politica'

// 1 = OPEN no protocolo WebSocket (nome no lugar de numero magico).
export const WS_OPEN = 1

export interface SocketMinimo {
  readyState: number
  onopen: (() => void) | null
  onmessage: ((ev: { data: unknown }) => void) | null
  onerror: ((ev: unknown) => void) | null
  onclose: ((ev: { code?: number } | null) => void) | null
  send(dados: string): void
  close(): void
}

export type ConstrutorSocket = new (url: string) => SocketMinimo

export interface OpcoesCliente {
  onMensagem?: (texto: string) => void
  /** Frame binário do servidor (Protobuf). Recebe ArrayBuffer cru. */
  onBinario?: (buf: ArrayBuffer | Uint8Array) => void
  onEstado?: (estado: EstadoConexao) => void
  onLog?: (linha: string) => void
  politica?: PoliticaReconexao
  WebSocketImpl?: ConstrutorSocket | null
}
