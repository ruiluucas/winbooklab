// Porte 1:1 dos casos de operacao de tests/nucleo.test.js + tipos.
import { describe, expect, test } from 'vitest'
import { ROTULO, VALIDADE_MS, acao, derivar, type MemoriaOperacao } from '../operacao'

describe('operacao (paridade)', () => {
  test('ligado so quando leitura e regra concordam', () => {
    expect(derivar({ ponte: true, ativo: true }).estado).toBe('ligado')
    expect(derivar({ ponte: true, ativo: false }).estado).toBe('ligando')
    expect(derivar({ ponte: false, ativo: false }).estado).toBe('parado')
  })

  test('leitura fora com motivo vira falhou e mostra o motivo', () => {
    const op = derivar({ ponte: false, ativo: false, ponteErro: 'initialize recusado' })
    expect(op.estado).toBe('falhou')
    expect(op.erro).toBe('initialize recusado')
  })

  test('sem leitura o estado nunca e "ligado"', () => {
    // sem frame: desconhecido; frame vazio: parado (a leitura esta fechada)
    expect(derivar(null).estado).toBe('desconhecido')
    expect(derivar({}).estado).toBe('parado')
  })

  test('parado nao volta no meio do clique (memoria curta)', () => {
    const mem: Partial<MemoriaOperacao> = {}
    const t = 1_000_000
    expect(derivar({ ponte: false, ativo: false }, t, mem as MemoriaOperacao).estado).toBe('parado')
    // o push que chega logo depois do envio de "ligar" ainda e o de antes
    expect(derivar({ ponte: false, ativo: false }, t + 300, mem as MemoriaOperacao).estado).toBe('parado')
    mem.estado = 'ligando'; mem.em = t + 300 // o app enviou o comando
    expect(derivar({ ponte: false, ativo: false }, t + 600, mem as MemoriaOperacao).estado).toBe('ligando')
    // passado o prazo, a verdade do core vale de novo
    expect(derivar({ ponte: false, ativo: false }, t + 300 + VALIDADE_MS + 1, mem as MemoriaOperacao).estado).toBe('parado')
  })

  test('acao do clique — parado liga, ligado para, Shift pede real', () => {
    expect(acao('parado', false)).toEqual({ cmd: 'ligar', modo: 'paper' })
    expect(acao('falhou', false)).toEqual({ cmd: 'ligar', modo: 'paper' })
    expect(acao('ligado', false)).toEqual({ cmd: 'parar' })
    expect(acao('ligando', false)).toEqual({ cmd: 'parar' })
    const real = acao('parado', true)
    expect(real.cmd).toBe('ligar')
    expect('modo' in real && real.modo).toBe('real')
    // Shift com a operacao ligada em paper = trocar para real, nao parar
    expect(acao('ligado', true)).toEqual({ cmd: 'ligar', modo: 'real', shifts: true })
  })
})

describe('operacao (invariantes)', () => {
  test('rotulo de cada estado; desconhecido e travessao', () => {
    expect(ROTULO).toEqual({ parado: 'parado', ligando: 'ligando…', ligado: 'ligado', falhou: 'falhou', desconhecido: '—' })
    expect(derivar(null).rotulo).toBe('—')
    expect(derivar({ ponte: true, ativo: true }).rotulo).toBe('ligado')
  })

  test('VALIDADE_MS e 2500 ms (o botao nao pisca no meio do clique)', () => {
    expect(VALIDADE_MS).toBe(2500)
  })

  test('ativo sem leitura nao e ligado: regra decidindo com ponta caida = parado', () => {
    expect(derivar({ ponte: false, ativo: true }).estado).toBe('parado')
  })

  test('pendente vira ligando mesmo sem leitura (comando enviado)', () => {
    expect(derivar({ ponte: false, ativo: false, pendente: true }).estado).toBe('ligando')
  })

  test('erro nao esconde leitura aberta: ligando > falhou', () => {
    expect(derivar({ ponte: true, ativo: false, ponteErro: 'aquecendo' }).estado).toBe('ligando')
  })

  test('derivar devolve erro null quando nao ha motivo', () => {
    expect(derivar({ ponte: false, ativo: false }).erro).toBeNull()
  })

  test('memoria recente nao mascara estado PIOOR (ligado legado com ponte caida)', () => {
    const mem = { estado: 'ligado', rotulo: 'ligado', erro: null, em: 1000 } as MemoriaOperacao
    const op = derivar({ ponte: true, ativo: true }, 1500, mem)
    expect(op.estado).toBe('ligado')
    expect(mem.em).toBe(1500) // memoria anda junto com o push
  })
})
