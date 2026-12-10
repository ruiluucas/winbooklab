

export type EstadoOperacao = 'parado' | 'ligando' | 'ligado' | 'falhou' | 'desconhecido'

export const VALIDADE_MS = 2500

export const ROTULO: Record<EstadoOperacao, string> = {
  parado: 'parado',
  ligando: 'ligando…',
  ligado: 'ligado',
  falhou: 'falhou',
  desconhecido: '—',
}

export interface Operacao {
  estado: EstadoOperacao
  rotulo: string
  erro: string | null
}

export interface MemoriaOperacao extends Operacao {
  em: number
}

export interface EntradaOperacao {
  ponte?: boolean | string | null
  ativo?: boolean | null
  pendente?: boolean | null
  ponteErro?: string | null
}

export function derivar(
  e: EntradaOperacao | null | undefined,
  agora: number = Date.now(),
  memoria: MemoriaOperacao | null = null,
): Operacao {

  const leitura = e?.ponte === true || e?.ponte === 'ligada' || e?.ponte === 'ligando'
  const erro = e?.ponteErro || null
  let estado: EstadoOperacao

  if (leitura && e?.ativo === true) estado = 'ligado'
  else if (e?.pendente) estado = 'ligando'
  else if (leitura) estado = 'ligando'
  else if (erro) estado = 'falhou'
  else if (!e) estado = 'desconhecido'
  else estado = 'parado'

  if (memoria) {
    const recente = memoria.em && (agora - memoria.em) < VALIDADE_MS
    if (estado === 'parado' && recente && memoria.estado !== 'parado') {

      return { estado: memoria.estado, rotulo: memoria.rotulo, erro: memoria.erro }
    }
  }
  const r: Operacao = { estado, rotulo: ROTULO[estado], erro }
  if (memoria) {
    memoria.estado = r.estado
    memoria.rotulo = r.rotulo
    memoria.erro = r.erro
    memoria.em = agora
  }
  return r
}

export interface ComandoLigar {
  cmd: 'ligar'
  modo: 'paper' | 'real'
  shifts?: true
}

export interface ComandoHistorico {
  cmd: 'historico'
  alvo: 'sessoes' | 'candles'
  dia?: string
  balde?: number
  horas?: number
}

export type Comando = ComandoLigar | { cmd: 'parar' } | ComandoHistorico

export function acao(estado: EstadoOperacao | string, comShift = false): Comando {
  if (comShift) return { cmd: 'ligar', modo: 'real', shifts: true }
  if (estado === 'ligado' || estado === 'ligando') return { cmd: 'parar' }
  return { cmd: 'ligar', modo: 'paper' }
}
