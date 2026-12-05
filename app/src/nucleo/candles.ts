// candles.ts — agrega os snapshots do WS em candles por tempo.
//
// POR QUE NAO PEDIR CANDLES AO SERVIDOR
//   O contrato so empurra `mid` a cada ~100 ms. Um candle e uma conta sobre esses
//   mid's: abertura, maxima, minima e fechamento por balde de tempo. Fazer isso no
//   cliente elimina a query que era o gargalo e permite trocar de timeframe
//   instantaneamente, sem pedir nada a ninguem.
//
// PRECO: usa MID (media bid/ask), nao o ultimo negocio. O contrato nao entrega
// tick a tick; se um dia entregar, push(ts, preco) aceita qualquer preco.
//
// SAIDA ja no formato do lightweight-charts: {time (s), open, high, low, close}.
// `time` em SEGUNDOS, nao milissegundos: e o que a lib espera e o que o MT5 manda.

export interface Candle {
  time: number
  /**
   * OHLC do candle — hoje SEMPRE mid (média bid/ask), nunca preço negociado.
   *
   * POR QUE ESTES QUATRO CONTINUAM SENDO O MID (05/12/2026)
   *   Todo consumidor (`useChart.partes.ts`, lightweight-charts) lê estes
   *   campos. Renomeá-los quebraria o desenho; trocar o conteúdo por `last`
   *   desenharia um preço que o gráfico nunca mostrou. Então o nome é legado e
   *   o significado passou a ser explícito nos campos `mid*` abaixo.
   *
   *   A distância entre mid e negócio é medida, não hipotética: em 04/12 às
   *   10:30 o low do mid ficou 147,5 pts abaixo do menor negócio do balde.
   *   Apresentar um como o outro é erro de registro, não de arredondamento.
   */
  open: number
  high: number
  low: number
  close: number
  /**
   * O MESMO OHLC, com o nome dizendo o que é.
   *
   * NÃO é um segundo cálculo: é a mesma agregação, copiada no ponto de
   * criação. Duas implementações do mesmo preço divergem com o tempo; uma
   * cópia feita no mesmo instante não pode divergir.
   *
   * Existem para que o passo seguinte (`last` como série principal) tenha
   * para onde apontar — e para que uma regressão de nome seja impossível:
   * um teste exige `midOpen === open` em todo candle, sempre.
   */
  midOpen: number
  midHigh: number
  midLow: number
  midClose: number
  /**
   * Contratos negociados no balde, somados da agressão do contrato.
   *
   * `null` = NÃO SEI (o core antigo não manda `volPorSegundo`, ou o balde
   * ainda não recebeu evento). Diferente de `0`, que afirma "nenhum negócio".
   *
   * POR QUE NÃO DERIVAR DE high/low (auditoria 04/12/2026 — P0)
   *   `useChart.partes.ts` fazia `volume = |high - low| * 10 + 1`, que é
   *   AMPLITUDE disfarçada de volume, e `.max(1, ...)` garantia que a barra
   *   nunca ficasse vazia. Um candle sem negócio nenhum mostrava volume 1.
   */
  volume: number | null
  /** Quantos eventos de agressão chegaram no balde. Diagnóstico, não sinal. */
  nTicks: number
}

export interface ResultadoPush {
  novo: boolean
  candle: Candle
}

export class AgregadorCandles {
  bucketSeg: number // duracao do candle em segundos (15, 60, 300...)
  max: number // quantos candles guardar
  lista: Candle[] // ordem crescente de time

  constructor(bucketSeg = 60, maxCandles = 2000) {
    this.bucketSeg = Math.max(1, bucketSeg | 0)
    this.max = Math.max(2, maxCandles | 0)
    this.lista = []
  }

  get tamanho(): number { return this.lista.length }
  get primeiro(): Candle | null { return this.lista[0] || null }
  get ultimo(): Candle | null { return this.lista[this.lista.length - 1] || null }

  // time do balde a que pertence o instante ts (epoch em segundos)
  baldeDe(ts: number): number {
    return Math.floor(ts / this.bucketSeg) * this.bucketSeg
  }

  // Recebe um preco no instante ts (s) e o volume agressivo do intervalo.
  // Devolve {novo, candle} ou null se a mensagem estava atrasada (nao
  // reescreve candle fechado — o high/low que ja foi para a tela nao pode
  // mudar).
  //
  // VOLUME REAL (auditoria 04/12/2026 — P0)
  //   `volumeAgressao` vem do `volPorSegundo` do contrato: contratos
  //   efetivamente negociados, nao a amplitude do candle. `null` significa
  //   "nao sei" e o candle guarda `null` — nunca 0 e nunca 1.
  push(ts: number, preco: number, volumeAgressao: number | null = null): ResultadoPush | null {
    if (!Number.isFinite(ts) || !Number.isFinite(preco)) return null
    const time = this.baldeDe(ts)
    const u = this.ultimo

    if (!u || time > u.time) {
      // Os `mid*` nascem copiados do MESMO preco, no mesmo instante. Nao ha
      // segunda conta: se `push` algum dia aceitar `last`, o mid continua vindo
      // daqui, e e a copia no ponto de criacao que impede as duas series de
      // divergirem por esquecimento.
      const c: Candle = { time, open: preco, high: preco, low: preco, close: preco,
                          midOpen: preco, midHigh: preco, midLow: preco, midClose: preco,
                          volume: volumeAgressao, nTicks: volumeAgressao === null ? 0 : 1 }
      this.lista.push(c)
      if (this.lista.length > this.max) this.lista.splice(0, this.lista.length - this.max)
      return { novo: true, candle: c }
    }
    if (time === u.time) {
      if (preco > u.high) u.high = preco
      if (preco < u.low) u.low = preco
      u.close = preco
      // Os mid* acompanham a MESMA atribuicao, na mesma linha — nao ha caminho
      // em que `high` mude e `midHigh` nao.
      if (preco > u.midHigh) u.midHigh = preco
      if (preco < u.midLow) u.midLow = preco
      u.midClose = preco
      // Acumula volume. `null` + numero vira numero (o dado chegou); numero +
      // `null` mantem o numero (nao apaga o que ja se sabe).
      if (volumeAgressao !== null) {
        u.volume = (u.volume ?? 0) + volumeAgressao
        u.nTicks += 1
      }
      return { novo: false, candle: u }
    }
    return null
  }

  // Reconstroi tudo a partir de uma lista ja ordenada de [ts, preco]. Usado ao
  // trocar de timeframe: o buffer guarda o historico cru.
  reconstruir(pontos: readonly (readonly [number, number])[] | null | undefined): Candle[] {
    this.lista = []
    for (const [ts, preco] of pontos || []) this.push(ts, preco)
    return this.lista
  }

  limpar(): void { this.lista = [] }

  // Copia rasa da lista: o `push` muta o ultimo candle no lugar (high/low/
  // close), entao compartilhar os objetos faria uma copia reescrever a outra.
  clone(): AgregadorCandles {
    const a = new AgregadorCandles(this.bucketSeg, this.max)
    a.lista = this.lista.slice()
    return a
  }
}