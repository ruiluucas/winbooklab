// DIAGNOSTICO temporario: ClienteWS contra o mock real na 8765.
import { test } from 'vitest'
import { ClienteWS } from '../reconexao'

test('DIAG conecta no mock real', async () => {
  const log: string[] = []
  const c = new ClienteWS('ws://127.0.0.1:8765', {
    onLog: (l) => log.push('L:' + l),
    onEstado: (e) => log.push('E:' + e),
    onMensagem: (t) => log.push('M:' + t.length),
  })
  console.log('WS injetado?', c.WS ? 'sim' : 'NAO')
  c.conectar()
  await new Promise((r) => setTimeout(r, 3000))
  console.log('LOG COMPLETO:', log)
  console.log('estado final:', c.estado)
}, 20000)
