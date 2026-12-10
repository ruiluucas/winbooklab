

export interface Candle {
  time: number

  open: number
  high: number
  low: number
  close: number

  midOpen: number
  midHigh: number
  midLow: number
  midClose: number

  volume: number | null

  nTicks: number
}

export interface ResultadoPush {
  novo: boolean
  candle: Candle
}

export class AgregadorCandles {
  bucketSeg: number
  max: number
  lista: Candle[]

  constructor(bucketSeg = 60, maxCandles = 2000) {
    this.bucketSeg = Math.max(1, bucketSeg | 0)
    this.max = Math.max(2, maxCandles | 0)
    this.lista = []
  }

  get tamanho(): number { return this.lista.length }
  get primeiro(): Candle | null { return this.lista[0] || null }
  get ultimo(): Candle | null { return this.lista[this.lista.length - 1] || null }

  baldeDe(ts: number): number {
    return Math.floor(ts / this.bucketSeg) * this.bucketSeg
  }

  push(ts: number, preco: number, volumeAgressao: number | null = null): ResultadoPush | null {
    if (!Number.isFinite(ts) || !Number.isFinite(preco)) return null
    const time = this.baldeDe(ts)
    const u = this.ultimo

    if (!u || time > u.time) {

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

      if (preco > u.midHigh) u.midHigh = preco
      if (preco < u.midLow) u.midLow = preco
      u.midClose = preco

      if (volumeAgressao !== null) {
        u.volume = (u.volume ?? 0) + volumeAgressao
        u.nTicks += 1
      }
      return { novo: false, candle: u }
    }
    return null
  }

  reconstruir(pontos: readonly (readonly [number, number])[] | null | undefined): Candle[] {
    this.lista = []
    for (const [ts, preco] of pontos || []) this.push(ts, preco)
    return this.lista
  }

  limpar(): void { this.lista = [] }

  clone(): AgregadorCandles {
    const a = new AgregadorCandles(this.bucketSeg, this.max)
    a.lista = this.lista.slice()
    return a
  }
}