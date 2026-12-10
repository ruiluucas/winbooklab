

import type { PoliticaReconexao } from './politica'

export interface AlvoQueda {
  parado: boolean
  ws: unknown
  timer: ReturnType<typeof setTimeout> | null
  pol: PoliticaReconexao
  onLog(linha: string): void
  onEstado(estado: 'desconectado'): void
  conectar(): void
}

export function tratarQueda(c: AlvoQueda, ev: { code?: number } | null): void {
  c.ws = null

  if (c.parado) { c.onEstado('desconectado'); return }
  c.onLog(`conexao caiu${ev && ev.code ? ' (' + ev.code + ')' : ''}`)
  c.onEstado('desconectado')
  agendar(c)
}

export function agendar(c: AlvoQueda): void {
  if (c.parado) return
  const espera = c.pol.proxima()
  c.onLog(`reconectando em ${espera} ms (tentativa ${c.pol.tentativas})`)
  if (c.timer) clearTimeout(c.timer)
  c.timer = setTimeout(() => {
    c.timer = null
    if (!c.parado) c.conectar()
  }, espera)
}
