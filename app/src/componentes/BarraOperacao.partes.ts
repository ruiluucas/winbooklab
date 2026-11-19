// BarraOperacao.partes — rótulos, cores e dicas do botão de operação.
//
// Separado do componente de propósito: é tudo tabela, sem estado nem efeito, e
// sai do caminho de quem lê a lógica do clique.
import type { EstadoOperacao, Operacao } from '../nucleo/operacao';
import type { MercadoState } from '../store/mercado';

export interface Aviso {
  texto: string;
  ruim: boolean;
}

export const COR: Record<EstadoOperacao, string> = {
  parado: 'border-panel-border text-panel-dim hover:text-panel-txt hover:border-[#2e3a52]',
  ligando: 'border-warn/50 text-warn',
  ligado: 'border-ok/50 text-ok',
  falhou: 'border-bad/50 text-bad',
  desconhecido: 'border-panel-border text-panel-dim',
};

export const TEXTO: Record<EstadoOperacao, string> = {
  parado: 'ligar',
  ligando: 'ligando',
  ligado: 'ligado',
  falhou: 'falhou',
  desconhecido: '—',
};

export const selOperacao = (s: MercadoState) => ({
  ativo: s.atual ? s.atual.ativo : null,
  ponte: s.atual ? s.atual.ponte : null,
  ponteErro: s.atual ? s.atual.ponteErro : null,
  modo: s.atual ? s.atual.modo : 'paper',
});

/** Dica do tooltip em linhas: título, subtítulo, detalhe (convenção do Tooltip). */
export function dicaDe(op: Operacao, modo: string): string[] {
  if (op.estado === 'ligado') {
    return [`Operação ligada em ${modo}`, 'Ponta: lendo o MT5. Regra: autorizada a decidir.',
      'Clique para parar (fecha as conexões com o MT5).'];
  }
  if (op.estado === 'ligando') {
    return ['Ligando: abrindo as conexões com o MT5', 'O botão vira "ligado" quando o core confirmar.'];
  }
  if (op.estado === 'falhou') {
    return ['A ponte não ligou', op.erro || 'motivo não informado', 'O MT5 está no ar? Clique para tentar de novo.'];
  }
  return [`Ligar em ${modo}: abre a leitura do MT5 e autoriza a estratégia`,
    'O modo (paper ou real) vem do seletor ao lado, nunca de atalho de teclado.'];
}
