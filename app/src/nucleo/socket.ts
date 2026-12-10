

import type { PoliticaReconexao, EstadoConexao } from './politica'

export type { EstadoConexao } from './politica'

export const WS_OPEN = 1

export interface SocketMinimo {
  readyState: number
  /** 'blob' (padrão do navegador) ou 'arraybuffer'. Sem setar para
   *  arraybuffer, frame binário chega como Blob e vira "ilegível". */
  binaryType?: string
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

  onBinario?: (buf: ArrayBuffer | Uint8Array) => void
  onEstado?: (estado: EstadoConexao) => void
  onLog?: (linha: string) => void
  politica?: PoliticaReconexao
  WebSocketImpl?: ConstrutorSocket | null
}
