// A mensagem do "subir tudo" não repete o que as pílulas já dizem.
//
// O DEFEITO (05/12/2026, apontado pelo usuário)
//
//   Depois de "subir tudo", o card mostrava a saída crua da operação:
//
//       mt5: ok · ponte: ok · core: ok
//
//   enquanto, ao lado, as pílulas já mostravam mt5/ponte/core com bolinha
//   verde. Três vezes a mesma informação: (1) a bolinha, (2) o token "ok",
//   (3) o "." separador. Pior: a linha FICAVA para sempre — não era um toast,
//   era estado permanente que nunca envelhecia.
//
// A REGRA
//   - Sucesso de "subir tudo" → mensagem NÃO aparece (as pílulas falam).
//   - Falha → mensagem aparece, e só com o que falhou.
//   - "subindo…" transitório continua aparecendo (é progresso, não resultado).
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
