// buffer.ts — buffer circular de colunas do bookmap.
//
// O QUE GUARDA POR COLUNA (um snapshot do book)
//   ts, mid, celulas: array de [lado, preco, volume] SO dos niveis com volume
//   compra, venda: volume agressivo, se o core mandar
//
// POR QUE OBJETO POR COLUNA E NAO ARRAY TIPADO COLUNAR
//   O ring e escrito por inteiro a cada push (a coluna inteira e substituida) e o
//   desenho le uma janela de algumas centenas de colunas. Objeto ganha em
//   legibilidade; o custo real estava na query, que nao existe mais.
//
// CAPACIDADE: `capacidade` colunas. Quando enche, sobrescreve a mais velha.
// `total` cresce sem limite para o eixo de tempo nao confundir coluna com indice.
//
// A escrita mora em buffer-anel.ts (inserir/escreveColuna) e a leitura de faixa
// em buffer-faixa.ts; aqui fica o objeto que o app segura.
import type { Coluna, EntradaBuffer } from './buffer-anel'
import { inserir } from './buffer-anel'
import { faixaPrecos } from './buffer-faixa'

export type { Coluna, EntradaBuffer } from './buffer-anel'
export { deEstado } from './buffer-faixa'

export class BufferColunas {
  capacidade: number
  cols: (Coluna | undefined)[]
  inicio: number // indice do ring da coluna mais velha
  total: number // colunas ja inseridas, na vida do buffer
  descartes: number // mensagens fora de ordem descartadas
  tsUltimo: number

  constructor(capacidade = 2000) {
    // 2 e o minimo: um ring de 1 nao tem "mais velha" para sobrescrever.
    this.capacidade = Math.max(2, capacidade | 0)
    this.cols = new Array<Coluna | undefined>(this.capacidade)
    this.inicio = 0
    this.total = 0
    this.descartes = 0
    this.tsUltimo = -Infinity
  }

  get tamanho(): number { return Math.min(this.total, this.capacidade) }

  vazio(): boolean { return this.tamanho === 0 }

  // indice logico (0 = mais velha) -> coluna
  em(i: number): Coluna | null {
    if (i < 0 || i >= this.tamanho) return null
    return this.cols[(this.inicio + i) % this.capacidade] || null
  }

  ultima(): Coluna | null { return this.em(this.tamanho - 1) }

  // Insere um snapshot. false = descartado (ts invalido ou atrasado).
  push(e: EntradaBuffer): boolean { return inserir(this, e) }

  // Faixa [lo, hi] dos precos de uma janela. null quando nao ha faixa (um preco
  // so, ou nenhum nivel) — devolver {lo: x, hi: x} faria a escala dividir por 0.
  faixaPrecos(quantas = this.tamanho): { lo: number; hi: number } | null {
    return faixaPrecos(this, quantas)
  }

  // Copia rasa dos indices: quem aplica um frame no estado puro recebe um ring
  // novo, nao o do store. As colunas ja escritas nao mudam mais.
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
