

import type { Coluna, EntradaBuffer } from './buffer-anel'
import { inserir } from './buffer-anel'
import { faixaPrecos } from './buffer-faixa'

export type { Coluna, EntradaBuffer } from './buffer-anel'
export { deEstado } from './buffer-faixa'

export class BufferColunas {
  capacidade: number
  cols: (Coluna | undefined)[]
  inicio: number
  total: number
  descartes: number
  tsUltimo: number

  constructor(capacidade = 2000) {

    this.capacidade = Math.max(2, capacidade | 0)
    this.cols = new Array<Coluna | undefined>(this.capacidade)
    this.inicio = 0
    this.total = 0
    this.descartes = 0
    this.tsUltimo = -Infinity
  }

  get tamanho(): number { return Math.min(this.total, this.capacidade) }

  vazio(): boolean { return this.tamanho === 0 }

  em(i: number): Coluna | null {
    if (i < 0 || i >= this.tamanho) return null
    return this.cols[(this.inicio + i) % this.capacidade] || null
  }

  ultima(): Coluna | null { return this.em(this.tamanho - 1) }

  push(e: EntradaBuffer): boolean { return inserir(this, e) }

  faixaPrecos(quantas = this.tamanho): { lo: number; hi: number } | null {
    return faixaPrecos(this, quantas)
  }

  clone(): BufferColunas {
    const b = new BufferColunas(this.capacidade)
    b.cols = this.cols.slice()
    b.inicio = this.inicio
    b.total = this.total
    b.descartes = this.descartes
    b.tsUltimo = this.tsUltimo
    return b
  }

  limpar(): void {
    this.cols = new Array<Coluna | undefined>(this.capacidade)
    this.inicio = 0
    this.total = 0
    this.descartes = 0
    this.tsUltimo = -Infinity
  }
}
