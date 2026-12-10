

export type EstadoConexao = 'conectando' | 'conectado' | 'desconectado'

export class PoliticaReconexao {
  base: number
  max: number
  fator: number
  tentativas: number

  constructor({ base = 2000, max = 30000, fator = 2 }: { base?: number; max?: number; fator?: number } = {}) {
    this.base = base
    this.max = max
    this.fator = fator
    this.tentativas = 0
  }

  proxima(): number {
    const espera = Math.min(this.max, this.base * Math.pow(this.fator, this.tentativas))
    this.tentativas++
    return espera
  }

  reset(): void { this.tentativas = 0 }
}
