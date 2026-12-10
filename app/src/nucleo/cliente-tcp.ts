/** Cliente do canal TCP (via ponte `window.tcp` do preload).
 *
 * Substitui o `ClienteWS`. A superficie é a mesma — `conectar`, `enviar`,
 * `encerrar`, `estado` — para o resto do app não mudar. O transporte é
 * raw TCP com framing [u32 tamanho][u8 tipo][corpo], decodificado no main.
 */

import type { EstadoConexao } from './politica'
import { PoliticaReconexao } from './politica'

export interface PonteTcp {
  abrir(host: string, porta: number, token: string): Promise<{ ok: boolean; msg: string }>
  fechar(): void
  enviar(obj: unknown): boolean
  aoReceber(cb: (f: { tipo: number; corpo: Uint8Array }) => void): () => void
  aoFechar(cb: () => void): () => void
}

interface GlobalTcp {
  tcp?: PonteTcp
  shm?: {
    abrir(caminho?: string): { ok: boolean; msg: string }
    fechar(): void
    stats(): Record<string, unknown>
  }
}

export interface OpcoesTcp {
  onBinario?: (buf: Uint8Array) => void
  onTexto?: (texto: string) => void
  onEstado?: (estado: EstadoConexao) => void
  onLog?: (linha: string) => void
  politica?: PoliticaReconexao
}

const DEC = new TextDecoder('utf-8')

export class ClienteTcp {
  declare host: string
  declare porta: number
  declare token: string
  declare onBinario?: (buf: Uint8Array) => void
  declare onTexto?: (texto: string) => void
  declare onEstado: (estado: EstadoConexao) => void
  declare onLog: (linha: string) => void
  declare pol: PoliticaReconexao
  declare estado: EstadoConexao
  declare parado: boolean
  declare timer: ReturnType<typeof setTimeout> | null
  declare recebidas: number
  declare enviadas: number
  declare private _soltar: (() => void) | null
  declare private _soltarFechou: (() => void) | null

  constructor(host: string, porta: number, token: string, op: OpcoesTcp = {}) {
    this.host = host
    this.porta = porta
    this.token = token
    this.onBinario = op.onBinario
    this.onTexto = op.onTexto
    this.onEstado = op.onEstado ?? (() => {})
    this.onLog = op.onLog ?? (() => {})
    this.pol = op.politica ?? new PoliticaReconexao()
    this.estado = 'desconectado'
    this.parado = false
    this.timer = null
    this.recebidas = 0
    this.enviadas = 0
  }

  private _muda(novo: EstadoConexao): void {
    if (this.estado === novo) return
    this.estado = novo
    this.onEstado(novo)
  }

  private _ponte(): PonteTcp | null {
    return (globalThis as unknown as GlobalTcp).tcp ?? null
  }

  async conectar(): Promise<void> {
    this.parado = false
    if (this.timer) { clearTimeout(this.timer); this.timer = null }

    const ponte = this._ponte()
    if (!ponte) {
      this._muda('desconectado')
      this.onLog('ponte TCP indisponivel neste runtime')
      return
    }

    this._soltar?.()
    this._soltar = ponte.aoReceber(({ tipo, corpo }) => {
      this.recebidas += 1
      if (tipo === 1) { this.onBinario?.(corpo); return }
      this.onTexto?.(DEC.decode(corpo))
    })

    this._soltarFechou?.()
    this._soltarFechou = ponte.aoFechar(() => {
      if (this.parado) return
      this.onLog('conexao tcp caiu')
      this.agendar()
    })

    this._muda('conectando')

    // SHM primeiro: o core publica o mesmo frame protobuf nos dois canais,
    // e a SHM nao depende de socket vivo.
    const viaShm = (globalThis as unknown as GlobalTcp).shm
    if (viaShm) {
      const s = viaShm.abrir()
      if (s.ok) {
        this.pol.reset()
        this._muda('conectado')
        this.onLog('conectado via shm')
        return
      }
      this.onLog('shm indisponivel: ' + s.msg)
    }

    this.onLog(`abrindo tcp://${this.host}:${this.porta}`)
    const r = await ponte.abrir(this.host, this.porta, this.token)
    if (r.ok) {
      this.pol.reset()
      this._muda('conectado')
      this.onLog('conectado em tcp://' + this.host + ':' + this.porta)
    } else {
      this.onLog('falha tcp: ' + r.msg)
      this.agendar()
    }
  }

  agendar(): void {
    if (this.parado) return
    const espera = this.pol.proxima()
    this._muda('desconectado')
    this.onLog(`reconectando em ${espera} ms`)
    this.timer = setTimeout(() => { void this.conectar() }, espera)
  }

  enviar(obj: unknown): boolean {
    const ponte = this._ponte()
    if (!ponte || this.estado !== 'conectado') return false
    const ok = ponte.enviar(obj)
    if (ok) this.enviadas += 1
    return ok
  }

  encerrar(): void {
    this.parado = true
    if (this.timer) { clearTimeout(this.timer); this.timer = null }
    this._soltar?.()
    this._soltar = null
    this._soltarFechou?.()
    this._soltarFechou = null
    ;(globalThis as unknown as GlobalTcp).shm?.fechar()
    this._ponte()?.fechar()
    this._muda('desconectado')
  }
}
