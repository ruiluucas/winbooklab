// ClienteWS: ciclo conectar/queda/reconexao sobre um socket falso.
// A politica de backoff tem teste proprio em reconexao.test.ts.
//
// Servidor WebSocket de verdade (node tem WebSocket global): prova que a fachada
// nao mudou em relacao ao nucleo JS original.
//
// AMBIENTE `node` NESTE ARQUIVO (07/12/2026 — medido)
//   O vitest.config.mts roda o projeto inteiro em `jsdom`. O jsdom substitui o
//   global `Event` por uma classe própria, e o `WebSocket` do undici (o nativo
//   do Node) faz `super.dispatchEvent(new Event(...))` checando a instância
//   contra a classe do Node. Resultado:
//
//       TypeError: The "event" argument must be an instance of Event.
//       Received an instance of Event
//       ERR_INVALID_ARG_TYPE  em WebSocket.dispatchEvent
//
//   O erro não estava no teste nem no ClienteWS — estava em misturar dois
//   runtimes num arquivo que só usa `node:http`, `node:crypto` e `node:net`.
//   Em ambiente `node` o `Event` é o mesmo dos dois lados.
//
//   A alternativa (passar o `Event` do Node de volta ao global antes de rodar)
//   foi descartada: remexer globais do jsdom afeta os outros testes do worker.
// @vitest-environment node
import { afterAll, describe, expect, test } from 'vitest'
import { ClienteWS } from '../reconexao'
import { servidorFalso, type ServidorFalso } from './servidor-falso'

const servidores: ServidorFalso[] = []
afterAll(() => { for (const s of servidores) { s.emissores.forEach((x) => x.destroy()); s.close() } })

describe('ClienteWS', () => {
  test('conecta, recebe, cai, reconecta em 2 s e envia comando', async () => {
    const srv = await servidorFalso()
    servidores.push(srv)
    const porta = (srv.address() as { port: number }).port
    const msgs: string[] = []
    const estados: string[] = []
    const cliente = new ClienteWS(`ws://127.0.0.1:${porta}`, {
      onMensagem: (t) => msgs.push(t),
      onEstado: (e) => estados.push(e),
    })

    await new Promise<void>((res) => {
      cliente.onEstado = (e) => { estados.push(e); if (e === 'conectado') res() }
      cliente.conectar()
    })
    srv.frame(JSON.stringify({ tipo: 'estado', dados: { ts: 1, mid: 132480 } }))
    await new Promise((r) => setTimeout(r, 80))
    expect(msgs.length).toBe(1)
    expect(JSON.parse(msgs[0]).dados.mid).toBe(132480)
    expect(cliente.enviar({ cmd: 'parar' })).toBe(true)
    expect(cliente.enviadas).toBe(1)

    // queda -> desconectado -> volta sozinho (base 2 s)
    srv.derruba()
    await new Promise((r) => setTimeout(r, 60))
    expect(estados.includes('desconectado')).toBe(true)
    const t0 = Date.now()
    await new Promise<void>((res) => {
      const espia = cliente.onEstado
      cliente.onEstado = (e) => { espia(e); if (e === 'conectado') res() }
    })
    const esperou = Date.now() - t0
    expect(esperou).toBeGreaterThanOrEqual(1800)
    expect(esperou).toBeLessThan(6000)

    cliente.encerrar()
    expect(cliente.estado).toBe('desconectado')
    expect(cliente.recebidas).toBe(1)
  }, 15000)

  test('comando com socket fechado devolve false em vez de estourar', () => {
    const c = new ClienteWS('ws://127.0.0.1:1', {})
    expect(c.enviar({ cmd: 'parar' })).toBe(false)
    c.encerrar()
  })

  test('sem WebSocket no runtime: loga e nao estoura', () => {
    // node 26 ja tem WebSocket global; forcar o absurdo aqui e o jeito de
    // exercitar o caminho "sem implementacao" que existe no Electron antigo.
    const logs: string[] = []
    const stub = Object.getOwnPropertyDescriptor(globalThis, 'WebSocket')
    Object.defineProperty(globalThis, 'WebSocket', { value: undefined, configurable: true })
    try {
      const c = new ClienteWS('ws://x', { WebSocketImpl: null, onLog: (l) => logs.push(l) })
      c.conectar()
      expect(c.WS).toBeNull()
      expect(logs).toEqual(['WebSocket indisponivel neste runtime'])
      expect(c.estado).toBe('desconectado')
      expect(c.timer).toBeNull()
    } finally {
      if (stub) Object.defineProperty(globalThis, 'WebSocket', stub)
    }
  })

  test('construtor que estoura agenda reconexao com backoff', () => {
    const logs: string[] = []
    const Ctor = function () { throw new Error('recusou') } as unknown as new (u: string) => never
    const c = new ClienteWS('ws://x', { WebSocketImpl: Ctor, onLog: (l) => logs.push(l) })
    c.conectar()
    expect(logs[0]).toBe('falha ao abrir: recusou')
    expect(logs[1]).toContain('reconectando em 2000 ms')
    c.encerrar()
    expect(c.timer).toBeNull()
  })

  test('encerrar no meio da queda nao agenda reconexao', () => {
    const estados: string[] = []
    const Ctor = function () { throw new Error('recusou') } as unknown as new (u: string) => never
    const c = new ClienteWS('ws://x', { WebSocketImpl: Ctor, onEstado: (e) => estados.push(e) })
    c.conectar()
    expect(c.timer).not.toBeNull() // agendou o retry
    // o construtor estourou: o estado ficou 'conectando'; encerrar leva a
    // 'desconectado' UMA vez e cancela o timer pendente.
    c.encerrar()
    expect(estados).toEqual(['conectando', 'desconectado'])
    expect(c.parado).toBe(true)
    expect(c.timer).toBeNull()
  })
})
