// politica.ts — a conta do backoff, sem socket nenhum.
//
// REQUISITO: se o WS cair, mostrar 'desconectado' e tentar de novo a cada 2 s.
// Backoff: 2 s fixo nas primeiras tentativas, dobrando ate 30 s. "A cada 2 s" e o
// comportamento no caso comum (container reiniciando leva < 2 s); o teto evita
// martelar um core que vai ficar horas fora.
//
// Puro: a espera e devolvida em ms, entao o teste roda sem esperar de verdade.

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

  // Proxima espera em ms, e incrementa o contador.
  proxima(): number {
    const espera = Math.min(this.max, this.base * Math.pow(this.fator, this.tentativas))
    this.tentativas++
    return espera
  }

  // Conexao abriu: volta ao ritmo base.
  reset(): void { this.tentativas = 0 }
}
