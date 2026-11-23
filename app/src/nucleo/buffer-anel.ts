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
  /** Volume DISCRETO por segundo: `[[epoch_s, compra, venda], ...]`.
   *  Cada coluna é preenchida com o balde do SEU segundo — sem rampa. */
  volPorSegundo?: Array<[number, number, number]> | null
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
  // VOLUME DA COLUNA — discreto por segundo.
  //
  // POR QUE NÃO USAR `volAgressivo` (janela móvel de 30 s)
  //   Ele é a soma dos últimos 30 s. Plotar esse acumulado em cada coluna
  //   produzia RAMPA: conforme os segundos antigos expiravam, o valor caía
  //   sozinho sem o mercado mudar — e as colunas do presente ficavam vazias
  //   enquanto a janela não enchia. O histograma contava uma história que não
  //   aconteceu.
  //
  //   Aqui cada coluna pega o balde do SEU segundo (`epoch_s`), que é o que
  //   realmente foi agredido ali. Zero rampa, zero vazio à direita.
  //
  // FALLBACK: core antigo não manda `volPorSegundo`. Nesse caso usa a janela
  // móvel (com a rampa) em vez de deixar a faixa vazia — dado degradado é
  // melhor que dado ausente, desde que se saiba qual é qual.
  if (e.volPorSegundo && e.volPorSegundo.length) {
    const seg = Math.floor(e.ts)
    // Busca binária: a lista vem ordenada por segundo, e ela tem até 300
    // entradas por frame. `find` linear × 300 colunas × 10 Hz = 900k
    // comparações por segundo; a binária é 8 por coluna.
    let lo = 0
    let hi = e.volPorSegundo.length - 1
    let achou: [number, number, number] | null = null
    while (lo <= hi) {
      const mid = (lo + hi) >> 1
      const [s] = e.volPorSegundo[mid]
      if (s === seg) { achou = e.volPorSegundo[mid]; break }
      if (s < seg) lo = mid + 1
      else hi = mid - 1
    }
    // Segundo sem negócio = 0. É ausência de agressão, não ausência de dado:
    // o book existe, só ninguém agrediu. Pintar 0 é correto aqui.
    col.compra = achou ? num(achou[1], 0) as number : 0
    col.venda = achou ? num(achou[2], 0) as number : 0
  } else if (e.volAgressivo) {
    col.compra = num(e.volAgressivo.compra, 0) as number
    col.venda = num(e.volAgressivo.venda, 0) as number
  }
}
