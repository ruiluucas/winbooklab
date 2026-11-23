// buffer-faixa.ts — leitura da janela visivel e conversao de estado.
//
// Ignora o `mid` de proposito: o mid pode sair da faixa dos niveis (book cruzado,
// dado velho) e esticar a escala ate o bookmap virar um risco no meio da tela.
import type { EstadoWS } from './tipos'
import { ladder as normalizarLadder } from './contrato'
import type { EntradaBuffer, Ring } from './buffer-anel'

// Faixa de preco de uma janela [tamanho-quantas, tamanho).
export function faixaPrecos(b: Ring, quantas: number): { lo: number; hi: number } | null {
  const n = Math.min(b.tamanho, Math.max(1, quantas))
  let lo = Infinity, hi = -Infinity
  for (let i = b.tamanho - n; i < b.tamanho; i++) {
    const c = b.em(i)
    if (!c) continue
    for (const [, p] of c.celulas) {
      if (p < lo) lo = p
      if (p > hi) hi = p
    }
  }
  // lo === hi = um preco so: sem faixa, a escala divide por zero.
  if (!(lo < hi)) return null
  return { lo, hi }
}

// Converte um `estado` normalizado em entrada do ring. `ladder` ja e Ladder
// aqui, mas passa pelo normalizador mesmo assim: quem chama pode ter montado a
// coluna na mao (replay do ring, teste).
export function deEstado(e: EstadoWS): EntradaBuffer {
  return {
    ts: e.ts,
    mid: e.mid,
    ladder: normalizarLadder(e.ladder),
    volAgressivo: e.volAgressivo || null,
    volPorSegundo: e.volPorSegundo || null,
  }
}
