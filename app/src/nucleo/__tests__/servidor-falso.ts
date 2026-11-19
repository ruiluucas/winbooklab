// Servidor WebSocket minimo para teste de reconexao.
//
// Handshake feito a mao (RFC 6455) porque nao queremos a dependencia `ws` so
// para teste. `derruba()` mata as conexoes de proposito para exercitar o
// backoff; `frame()` escreve um texto em todas as conexoes abertas.
import { createServer } from 'node:http'
import { createHash } from 'node:crypto'
import type { Server, Socket } from 'node:net'

export interface ServidorFalso extends Server {
  emissores: Socket[]
  frame: (texto: string) => void
  derruba: () => void
}

const GUID = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'

export function servidorFalso(): Promise<ServidorFalso> {
  const srv = createServer() as unknown as ServidorFalso
  const conns = new Set<Socket>()

  srv.on('upgrade', (req, sock) => {
    const accept = createHash('sha1')
      .update(req.headers['sec-websocket-key'] + GUID)
      .digest('base64')
    sock.write('HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n' +
      `Sec-WebSocket-Accept: ${accept}\r\n\r\n`)
    conns.add(sock)
    sock.on('close', () => conns.delete(sock))
    sock.on('error', () => conns.delete(sock))
    srv.emissores.push(sock)
  })

  srv.emissores = []

  srv.frame = (texto) => {
    const p = Buffer.from(texto)
    const cab = p.length < 126
      ? Buffer.from([0x81, p.length])
      : Buffer.from([0x81, 126, p.length >> 8, p.length & 255])
    for (const s of conns) {
      try { s.write(Buffer.concat([cab, p])) } catch { /* caiu */ }
    }
  }

  srv.derruba = () => {
    for (const s of conns) { try { s.destroy() } catch { /* ja caiu */ } }
    conns.clear()
  }

  return new Promise((res) => srv.listen(0, '127.0.0.1', () => res(srv)))
}
