

import { describe, expect, it } from 'vitest'

import { mensagemDaSubida } from './PainelStack.partes'

const passo = (peca: string, ok: boolean) => ({ peca, ok })

describe('mensagemDaSubida', () => {
  it('tudo ok não gera mensagem', () => {
    expect(mensagemDaSubida([passo('mt5', true), passo('ponte', true)], true)).toBeNull()
  })

  it('falha gera mensagem só com o que falhou', () => {
    const m = mensagemDaSubida(
      [passo('mt5', true), passo('ponte', false), passo('core', true)],
      false,
    )
    expect(m).toBeTruthy()
    expect(m!.texto).toContain('ponte')
    expect(m!.texto).not.toContain('mt5')
    expect(m!.ruim).toBe(true)
  })

  it('a mensagem não tem "ok" sobrando de peça que já está na pílula', () => {
    const m = mensagemDaSubida([passo('mt5', true), passo('core', false)], false)
    expect(m!.texto).not.toMatch(/\bok\b/)
  })

  it('todas falharam: lista todas', () => {
    const m = mensagemDaSubida([passo('mt5', false), passo('ponte', false)], false)
    expect(m!.texto).toContain('mt5')
    expect(m!.texto).toContain('ponte')
  })

  it('sem passos e ok=true: nada a dizer', () => {
    expect(mensagemDaSubida([], true)).toBeNull()
  })

  it('sem passos e ok=false: avisa que falhou sem inventar peça', () => {
    const m = mensagemDaSubida([], false)
    expect(m).toBeTruthy()
    expect(m!.ruim).toBe(true)
    expect(m!.texto).not.toContain('undefined')
  })
})
