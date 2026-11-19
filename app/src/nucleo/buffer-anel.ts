// buffer-anel.ts — a maquina do ring: escrita por frame e leitura de faixa.
//
// POR QUE FORA DA CLASSE
//   `BufferColunas` ficou grande demais com os metodos de escrita dentro. O estado
//   da classe (cols/inicio/total/descartes/tsUltimo) e publico de proposito: assim
//   esta parte vive solta, testavel, sem getter de mentira.
import type { Celula, VolAgressivo } from './tipos'
import { ladder as normalizarLadder, num } from './contrato'

export interface Coluna {
  ts: number
  mid: number | null
  celulas: Celula[] // so os niveis com volume > 0
  compra: number
  venda: number
}

// O que o ring precisa do frame. `ts` invalido = frame descartado.
export interface EntradaBuffer {
  ts: number
  mid?: number | null
  ladder?: readonly unknown[]
  volAgressivo?: VolAgressivo | null
}

// O que as funcoes soltas precisam enxergar do ring.
export interface Ring {
  capacidade: number
  cols: (Coluna | undefined)[]
  inicio: number
  total: number
  descartes: number
  tsUltimo: number
  tamanho: number
  em(i: number): Coluna | null
  ultima(): Coluna | null
}

// Insere um snapshot.
// Descarta se: ts ausente/invalido; ts menor que o ultimo (mensagem atrasada de
// reconexao — reescrever o passado bagunca o eixo de tempo).
// ts IGUAL ao ultimo atualiza a coluna em vez de duplicar — o core manda 10
// msg/s e pode repetir o snapshot quando nada mudou.
export function inserir(b: Ring, e: EntradaBuffer): boolean {
  if (!e || !Number.isFinite(e.ts)) return false
  if (e.ts === b.tsUltimo) {
    const u = b.ultima()
    if (u) { escreveColuna(u, e); return true }
  }
  if (e.ts < b.tsUltimo) {
    b.descartes++
    return false
  }
  // cheio: sobrescreve a mais velha e anda o inicio; senao ocupa a proxima casa
  if (b.total >= b.capacidade) {
    b.cols[b.inicio] = nova(e)
    b.inicio = (b.inicio + 1) % b.capacidade
  } else {
    b.cols[(b.inicio + b.total) % b.capacidade] = nova(e)
  }
  b.total++
  b.tsUltimo = e.ts
  return true
}

function nova(e: EntradaBuffer): Coluna {
  const col: Coluna = { ts: e.ts, mid: null, celulas: [], compra: 0, venda: 0 }
  escreveColuna(col, e)
  return col
}

// Volume 0 nao e parede: um nivel com 0 nao pinta nada e so polui a coluna.
export function escreveColuna(col: Coluna, e: EntradaBuffer): void {
  const cel: Celula[] = []
  for (const [l, p, v] of normalizarLadder(e.ladder)) {
    if (v > 0) cel.push([l, p, v])
  }
  col.ts = e.ts
  col.mid = num(e.mid)
  col.celulas = cel
  if (e.volAgressivo) {
    col.compra = num(e.volAgressivo.compra, 0) as number
    col.venda = num(e.volAgressivo.venda, 0) as number
  }
}
