/** Cliente do canal core -> app, agora via /dev/shm (ponte `window.tcp`).
 *
 * SUBSTITUI o cliente TCP (10/12/2026). A superfície é a mesma — `conectar`,
 * `enviar`, `encerrar`, `estado` — para o resto do app não mudar. O que muda
 * é o transporte:
 *
 *   antes  socket 127.0.0.1:8766, framing [u32 tamanho][u8 tipo][corpo]
 *   agora  /dev/shm/<nome>,       anel de slots no mesmo corpo protobuf
 *
 * POR QUE O NOME DA PONTE NÃO MUDOU
 *   O preload expõe `window.tcp` como fachada do canal SHM (mesmos métodos
 *   `abrir/enviar/fechar`). Renomear custaria mudar este arquivo, os testes
 *   dele e quem o instancia, sem ganho de comportamento. Um nome, um canal.
 *
 * O QUE O SOCKET TINHA E A SHM NÃO TEM
 *   `close` avisava a queda e `agendar()` reagendava. A SHM não avisa:
 *   arquivo ausente é o sinal, e `abrir()` devolve `ok:false` com a mensagem
 *   do `LeitorSHM` ("arquivo ausente"). Não há erro de socket a traduzir —
 *   só `shm indisponivel: <motivo>`, que é exatamente o que aconteceu.
 *
 * HISTÓRICO É DO CORE, NÃO DO ARQUIVO
 *   Se o core reinicia, o arquivo é recriado e a `seq` volta a 1. O
 *   `LeitorSHM` trata (`seqGlobal < ultimaSeq` → zera o contador e relê do
 *   início). Aqui não há nada a fazer: o anel entrega o frame mais recente,
 *   e a tela é redesenho — não replay.
 */

import type { EstadoConexao } from './politica'
import { PoliticaReconexao } from './politica'

export interface PonteTcp {
  abrir(host: string, porta: number, token: string): Promise<{ ok: boolean; msg: string }>
  fechar(): void
  enviar(obj: unknown): boolean | Promise<{ ok: boolean; msg?: string }>
  aoReceber(cb: (f: { tipo: number; corpo: Uint8Array }) => void): () => void
  aoFechar(cb: () => void): () => void
}

interface GlobalTcp {
  tcp?: PonteTcp
  shm?: {
    abrir(caminho?: string): { ok: boolean; msg: string }
    fechar(): void
    stats(): Record<string, unknown>
    abrirComando?(): { ok: boolean; msg: string }
    fecharComando?(): void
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
    // host/porta não são usados pelo canal por arquivo; ficam na assinatura
    // porque quem cria o cliente os passa e não vale mudar a fábrica por isso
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
      this.onLog('ponte de canal indisponivel neste runtime')
      return
    }

    this._soltar?.()
    this._soltar = ponte.aoReceber(({ tipo, corpo }) => {
      this.recebidas += 1
      if (tipo === 1) { this.onBinario?.(corpo); return }
      if (tipo !== 5) { try { this.onTexto?.(DEC.decode(corpo)) } catch { /* */ } }
    })

    this._soltarFechou?.()
    this._soltarFechou = ponte.aoFechar(() => {
      if (this.parado) return
      this.onLog('canal caiu')
      this.agendar()
    })

    this._muda('conectando')

    // Os argumentos de `abrir` não são usados pelo canal por arquivo; a
    // assinatura é mantida porque o preload é o dono do transporte.
    const r = await ponte.abrir(this.host, this.porta, this.token)
    if (r.ok) {
      this.pol.reset()
      this._muda('conectado')
      this.onLog('conectado via shm')
    } else {
      this.onLog('shm indisponivel: ' + r.msg)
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
    const r = ponte.enviar(obj)
    // O `enviar` do canal SHM devolve Promise (espera o ACK no `.rsp`); o
    // tipo aceita os dois porque o TCP antigo respondia síncrono.
    if (r && typeof (r as Promise<unknown>).then === 'function') {
      void (r as Promise<{ ok: boolean; msg?: string }>).then((resp) => {
        if (resp && resp.ok) this.enviadas += 1
        else this.onLog('comando recusado: ' + (resp?.msg ?? 'sem detalhe'))
      })
      return true
    }
    if (r === true) this.enviadas += 1
    return r === true
  }

  encerrar(): void {
    this.parado = true
    if (this.timer) { clearTimeout(this.timer); this.timer = null }
    this._soltar?.()
    this._soltar = null
    this._soltarFechou?.()
    this._soltarFechou = null
    const g = globalThis as unknown as GlobalTcp
    g.shm?.fecharComando?.()
    g.shm?.fechar()
    this._ponte()?.fechar()
    this._muda('desconectado')
  }
}
