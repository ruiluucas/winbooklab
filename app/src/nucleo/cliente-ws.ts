// cliente-ws.ts — o ciclo conectar/queda/reconexao sobre o socket injetado.
//
// Fica ao lado de reconexao.ts para respeitar a regra de 120 linhas; a API
// publica continua saindo de reconexao.ts. A regra da queda mora em
// cliente-queda.ts.
import { PoliticaReconexao, type EstadoConexao } from './politica'
import { WS_OPEN } from './socket'
import type { ConstrutorSocket, OpcoesCliente, SocketMinimo } from './socket'
import { agendar, tratarQueda } from './cliente-queda'
import { abrirSocket, mensagemDe } from './cliente-abrir'

/**
 * Anexa `?token=` na URL do handshake — o que `politica_ws.py` exige.
 *
 * POR QUE ESTA FUNÇÃO EXISTE (04/12/2026)
 *   O core recusa origem `file://`/`null` sem token, e é essa a origem que o
 *   Electron manda em `loadFile()`. O preload expõe `__WBL_WS_TOKEN__` desde
 *   a primeira versão; nenhum código do renderer lia. Medido: 205 recusas
 *   "origem opaca file://" no log do core, com o coletor ativo e a tela
 *   dizendo "core desconectado" — a proteção existia de um lado só.
 *
 * REGRAS
 *   - Sem token: devolve a URL INTACTA. Nada de `?token=undefined`.
 *   - Token vazio/whitespace: idem (falhar visível, não mandar lixo).
 *   - Se o usuário já pôs `token` na URL, respeita a dele.
 *   - Preserva a query existente (`?x=1` + token vira `?x=1&token=...`).
 */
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
    // URL malformada: não inventa nada, deixa o erro aparecer na conexão.
    return url
  }
}

/**
 * Pede o codec binário ao servidor.
 *
 * SEPARADO DE `urlComToken` de propósito: aquele é sobre AUTENTICAÇÃO e tem
 * um contrato testado ("sem token, a URL fica intacta"). Misturar codec ali
 * quebraria essa promessa — e foi o que aconteceu na primeira tentativa.
 */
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
  /** Frame binário (Protobuf). Ausente = ignora binário, como antes. */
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

  // Sem `WebSocketImpl` cai no global (Electron). `??` e nao `||`: null
  // injetado de proposito significa "finge que nao existe WebSocket".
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

  // Um estado por transicao: nao repete (o app loga cada aviso uma vez).
  private _muda(novo: EstadoConexao): void {
    if (this.estado === novo) return
    this.estado = novo
    this.onEstado(novo)
  }

  // Transicao para cliente-abrir.ts (ver AlvoAbrir.muda: chamar onEstado ali
  // deixava este.estado preso em 'desconectado').
  muda(novo: EstadoConexao): void { this._muda(novo) }

  conectar(): void {
    this.parado = false
    if (this.timer) { clearTimeout(this.timer); this.timer = null }
    // abrirSocket ja avisa 'conectando'/'desconectado' e agenda o retry quando
    // o construtor estoura (ver cliente-abrir.ts).
    const ws = abrirSocket(this)
    if (!ws) return
    this.ws = ws
    this._ligarEventos(ws)
  }

  private _ligarEventos(ws: SocketMinimo): void {
    ws.onopen = () => {
      this.pol.reset() // abriu: volta para 2 s na proxima queda
      this._muda('conectado')
      this.onLog('conectado em ' + this.url)
    }
    // FRAME BINÁRIO (Protobuf) vs TEXTO (JSON legado).
    //
    // Antes: `String(ev.data)` sobre um ArrayBuffer produzia
    // "[object ArrayBuffer]" e o app parava de desenhar SEM erro — o
    // mesmo padrão do `reconexao.js:117`. Agora o binário é repassado cru
    // para quem sabe decodificar, e o texto segue o caminho de sempre.
    ws.onmessage = (ev) => {
      this.recebidas++
      const d = ev.data
      if (typeof d === 'string') { this.onMensagem(d); return }
      if (d instanceof ArrayBuffer) { this.onBinario?.(d); return }
      if (d instanceof Uint8Array) { this.onBinario?.(d); return }
      this.onMensagem(String(d))
    }
    // onerror nao loga: todo erro de socket termina em onclose e a linha sairia
    // duplicada no painel de diagnostico.
    ws.onerror = () => { /* ver _caiu */ }
    ws.onclose = (ev) => { this._caiu(ev) }
  }

  private _caiu(ev: { code?: number } | null): void {
    tratarQueda(this, ev)
  }

  // Chamado pelo abrirSocket quando o construtor estoura.
  agendar(): void {
    agendar(this)
  }

  // Envia objeto JSON. true se saiu pelo socket.
  enviar(obj: unknown): boolean {
    if (!this.ws || this.ws.readyState !== WS_OPEN) { // 1 = OPEN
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

  // Encerra de vez (app fechando). Nao reconecta.
  encerrar(): void {
    this.parado = true
    if (this.timer) { clearTimeout(this.timer); this.timer = null }
    if (this.ws) {
      try { this.ws.close() } catch { /* ja fechado */ }
      this.ws = null
    }
    this._muda('desconectado')
  }
}

// O que cliente-queda.ts precisa enxergar deste cliente.
export type { AlvoQueda } from './cliente-queda'
