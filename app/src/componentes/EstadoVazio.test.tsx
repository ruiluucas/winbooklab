// EstadoVazio — o "igual" das telas em que NÃO há dado.
//
// O PROBLEMA (pedido de 04/12/2026: "deixar os avisos de coisas vazias ou
// desconectadas mais bonitinhos")
//
//   Cada painel inventava o próprio jeito de dizer "não tenho nada":
//
//     Layout.tsx:190  <div className="...p-3.5 text-[11px] text-panel-dim">
//                       aguardando o primeiro estado do core…
//                     </div>
//     Layout.tsx:195  <Painel><span className="text-[11px] text-panel-dim">
//                       — sem trades —
//                     </span></Painel>
//     PainelStack:101 <span className="text-[11px] text-panel-dim">
//                       controle da stack só existe no app (Electron)…
//                     </span>
//
//   Três caixas, três tamanhos de respiro, três tons. E o texto solto não
//   diz se aquilo é TRANSITÓRIO (vai chegar), DEGRADADO (chega mal) ou
//   PERMANENTE (nunca vai chegar) — que é a única pergunta que o operador
//   faz ao ver um painel vazio.
//
// A REGRA
//   1. Um componente só, com ícone + título + explicação curta.
//   2. O TOM carrega o significado: `neutro` (vai chegar), `warn` (chegando
//      mal / desatualizado), `bad` (falhou).
//   3. Nunca um texto solto de uma linha: título sempre.
//   4. `papel="dica"` permite o estilo discreto de rodapé dentro de painel
//      que já existe (o caso do stack), sem virar um card dentro do card.

import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import { Inbox } from 'lucide-react'

import { EstadoVazio, TOM_VAZIO } from './EstadoVazio'

describe('EstadoVazio', () => {
  it('mostra título e explicação, não um texto solto', () => {
    render(
      <EstadoVazio
        icone={Inbox}
        titulo="aguardando o core"
        texto="o painel preenche no primeiro estado"
      />,
    )
    expect(screen.getByText('aguardando o core')).toBeTruthy()
    expect(screen.getByText('o painel preenche no primeiro estado')).toBeTruthy()
  })

  it('o ícone é decorativo (título já nomeia)', () => {
    const { container } = render(<EstadoVazio icone={Inbox} titulo="vazio" />)
    const svg = container.querySelector('svg')
    expect(svg).toBeTruthy()
    expect(svg!.getAttribute('aria-hidden')).toBe('true')
  })

  it('cada tom existe e pinta o título', () => {
    for (const [nome, cls] of Object.entries(TOM_VAZIO)) {
      const { container, unmount } = render(
        <EstadoVazio icone={Inbox} titulo={`t-${nome}`} tom={nome as never} />,
      )
      const alvo = container.querySelector('[data-tom]')
      expect(alvo, `tom ${nome} não marcou data-tom`).toBeTruthy()
      // O TOM pinta o TÍTULO, não a caixa: a caixa recebe o aro (`anel`).
      // A primeira versão deste teste exigia `titulo` no className da caixa e
      // reprovava o componente certo — a informação de cor mora no texto.
      const tituloEl = screen.getByText(`t-${nome}`)
      expect(tituloEl.className).toContain((cls as { titulo: string }).titulo)
      expect(alvo!.className).toContain((cls as { anel: string }).anel)
      unmount()
    }
  })

  it('sem texto, não desenha parágrafo vazio', () => {
    const { container } = render(<EstadoVazio icone={Inbox} titulo="só título" />)
    expect(container.querySelectorAll('p').length).toBe(0)
  })

  it('papel=dica é mais discreto que o card padrão', () => {
    const { container: card } = render(<EstadoVazio icone={Inbox} titulo="a" />)
    const { container: dica } = render(<EstadoVazio icone={Inbox} titulo="b" papel="dica" />)

    const c = card.firstElementChild!.className
    const d = dica.firstElementChild!.className

    expect(c).toContain('rounded')
    expect(d).not.toContain('rounded-[10px]')
  })

  it('ação opcional aparece como botão acessível', () => {
    render(
      <EstadoVazio
        icone={Inbox}
        titulo="desconectado"
        acao={{ rotulo: 'usar 8765', aoClicar: () => {} }}
      />,
    )
    expect(screen.getByRole('button', { name: 'usar 8765' })).toBeTruthy()
  })
})
