// cliente-abrir.ts — o passo "criar o socket" do ClienteWS.
//
// Separado por tamanho. Regra propria: um construtor que estoura NAO e erro fatal
// — e a mesma coisa que uma queda, entao agenda e tenta de novo. Alias para abrir
// um WebSocket pode falhar por DNS/porta ocupada transitória.
import type { EstadoConexao } from './politica'
import type { ConstrutorSocket, SocketMinimo } from './socket'

// Erro de runtime pode ser Error, string ou qualquer coisa (Electron manda
// Event). Sempre sai texto, nunca "undefined".
export const mensagemDe = (e: unknown): string =>
  e && typeof e === 'object' && 'message' in e
    ? String((e as { message: unknown }).message)
    : String(e)

export interface AlvoAbrir {
  WS: ConstrutorSocket | null
  url: string
  onLog(linha: string): void
  /**
   * TRANSICAO de estado do dono, nao o callback de notificacao.
   *
   * Chamar `onEstado` daqui era bug: `onEstado` avisa o app, mas nao atualiza
   * `ClienteWS.estado`. O cliente ficava com `estado === 'desconectado'` durante
   * a conexao, e a queda seguinte caia num caminho que nao agendava reconexao.
   * Quem muda estado e o dono, por `_muda()` — que deduplica e notifica.
   */
  muda: (estado: EstadoConexao) => void
  agendar(): void
}

// Devolve o socket criado, ou null (ja avisou/logou e o chamador para).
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
