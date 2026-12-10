

import { PoliticaReconexao, type EstadoConexao } from './politica'
import { WS_OPEN } from './socket'
import type { ConstrutorSocket, OpcoesCliente, SocketMinimo } from './socket'
import { agendar, tratarQueda } from './cliente-queda'
import { abrirSocket, mensagemDe } from './cliente-abrir'

export function urlComToken(
  url: string,
  token: string | null | undefined,
): string {
  const t = (token ?? '').trim()
  if (!t) return url
  try {
    const u = new URL(url)
    if (u.searchParams.has('token')) return url
    u.searchParams.set('token', t)
    return u.toString()
  } catch {

    return url
  }
}

export function urlComCodec(
  url: string,
  codec: 'json' | 'protobuf' = 'protobuf',
): string {
  try {
    const u = new URL(url)
    u.searchParams.set('codec', codec)
    return u.toString()
  } catch {
    return url
  }
}

export class ClienteWS {
  url: string
  onMensagem: (texto: string) => void

  onBinario?: (buf: ArrayBuffer | Uint8Array) => void
  onEstado: (estado: EstadoConexao) => void
  onLog: (linha: string) => void
  pol: PoliticaReconexao
  WS: ConstrutorSocket | null
  ws: SocketMinimo | null
  estado: EstadoConexao
  timer: ReturnType<typeof setTimeout> | null
  parado: boolean
  recebidas: number
  enviadas: number

  constructor(url: string, { onMensagem, onBinario, onEstado, onLog, politica, WebSocketImpl }: OpcoesCliente = {}) {
    const Global = typeof WebSocket !== 'undefined' ? (WebSocket as unknown as ConstrutorSocket) : null
    this.url = url
    this.onMensagem = onMensagem || (() => {})
    this.onBinario = onBinario
    this.onEstado = onEstado || (() => {})
    this.onLog = onLog || (() => {})
    this.pol = politica || new PoliticaReconexao()
    this.WS = WebSocketImpl ?? Global
    this.ws = null
    this.estado = 'desconectado'
    this.timer = null
    this.parado = false
    this.recebidas = 0
    this.enviadas = 0
  }

  private _muda(novo: EstadoConexao): void {
    if (this.estado === novo) return
    this.estado = novo
    this.onEstado(novo)
  }

  muda(novo: EstadoConexao): void { this._muda(novo) }

  conectar(): void {
    this.parado = false
    if (this.timer) { clearTimeout(this.timer); this.timer = null }

    const ws = abrirSocket(this)
    if (!ws) return
    this.ws = ws
    this._ligarEventos(ws)
  }

  private _ligarEventos(ws: SocketMinimo): void {
    ws.onopen = () => {
      this.pol.reset()
      this._muda('conectado')
      this.onLog('conectado em ' + this.url)
    }

    // O WebSocket do navegador/Electron entrega binario como Blob por
    // padrao. Sem isto, `e.data` nao e ArrayBuffer nem Uint8Array, cai no
    // onMensagem(String(d)) -> JSON.parse('[object Blob]') -> "frame
    // ilegivel do core" a cada push. Medido: 5 frames BIN, todos viravam
    // ilegiveis.
    try { ws.binaryType = 'arraybuffer' } catch { /* runtime sem a prop */ }

    ws.onmessage = (ev) => {
      this.recebidas++
      const d = ev.data
      if (typeof d === 'string') { this.onMensagem(d); return }
      if (d instanceof ArrayBuffer) { this.onBinario?.(d); return }
      if (d instanceof Uint8Array) { this.onBinario?.(d); return }
      const BlobCtor = (globalThis as { Blob?: typeof Blob }).Blob
      if (BlobCtor && d instanceof BlobCtor) {
        d.arrayBuffer()
          .then((buf) => this.onBinario?.(buf))
          .catch(() => this.onLog('blob ilegivel do core'))
        return
      }
      this.onMensagem(String(d))
    }

    ws.onerror = () => {  }
    ws.onclose = (ev) => { this._caiu(ev) }
  }

  private _caiu(ev: { code?: number } | null): void {
    tratarQueda(this, ev)
  }

  agendar(): void {
    agendar(this)
  }

  enviar(obj: unknown): boolean {
    if (!this.ws || this.ws.readyState !== WS_OPEN) {
      this.onLog('sem conexao: comando nao enviado')
      return false
    }
    try {
      this.ws.send(JSON.stringify(obj))
      this.enviadas++
      return true
    } catch (e) {
      this.onLog('falha ao enviar: ' + mensagemDe(e))
      return false
    }
  }

  encerrar(): void {
    this.parado = true
    if (this.timer) { clearTimeout(this.timer); this.timer = null }
    if (this.ws) {
      try { this.ws.close() } catch {  }
      this.ws = null
    }
    this._muda('desconectado')
  }
}

export type { AlvoQueda } from './cliente-queda'
