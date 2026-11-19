// SeletorModo — escolhe PAPER ou REAL sem atalho escondido.
//
// POR QUE TIRAR O SHIFT
//   A troca de modo era Shift+clique no botão de operação. Dois problemas, e o
//   segundo é grave:
//     1. atalho escondido não se descobre — o operador não sabe que existe;
//     2. errar o alvo entre "parar" e "mudar para dinheiro real" é o pior
//        par de vizinhos que um botão pode ter. Uma tecla esquecida apertada
//        vira prompt de modo real.
//   Agora o modo é um alvo PRÓPRIO, com o nome escrito, longe do play/stop.
//
// POR QUE O CONFIRMO CONTINUA
//   Não é cerimônia: `LigarPonta._abrir` recusa `real` sem a palavra exata, no
//   core. A caixa é a primeira trava; o core é a segunda. Tirar daqui não
//   adiantaria — e ter as duas é o que faz uma delas valer.
import { useState } from 'react';
import { Tooltip } from './Tooltip';
import { enviar } from '../store/conexao';

export type Modo = 'paper' | 'real';

/** Pergunta o CONFIRMO. Devolve true só com a palavra exata. */
function confirmaReal(): boolean {
  const txt = window.prompt(
    'MODO REAL\n\nO robô vai enviar ordens de verdade para a corretora.\n'
    + 'Digite CONFIRMO para continuar:',
  );
  return (txt || '').trim().toUpperCase() === 'CONFIRMO';
}

export function SeletorModo({
  modo, ligado, desabilitado, onAviso, aoEscolher,
}: {
  modo: Modo;
  ligado: boolean;       // a operação está ligada agora?
  desabilitado: boolean; // sem conexão com o core
  onAviso: (texto: string, ruim?: boolean) => void;
  /** Guarda a escolha para o próximo "ligar" (a operação está parada). */
  aoEscolher: (m: Modo) => void;
}) {
  const [pedindo, setPedindo] = useState(false);

  const trocar = (alvo: Modo) => {
    if (alvo === modo || pedindo) return;
    // Ir para REAL exige o CONFIRMO. Voltar para PAPER é silencioso: sair do
    // risco não precisa de cerimônia — entrar precisa.
    if (alvo === 'real' && !confirmaReal()) {
      onAviso('modo real cancelado', true);
      return;
    }
    // O MODO É PREFERÊNCIA, NÃO SÓ ESTADO.
    //   Antes: com a operação parada, trocar de modo mandava `parar` — o que não
    //   faz nada e some com a escolha do operador. Ele clicava REAL, via "modo:
    //   real" na tela, e o próximo `ligar` abria em PAPER. A preferência tem que
    //   sobreviver ao parado.
    //
    //   Agora: com a operação LIGADA, trocar já vale (`ligar` no novo modo — o
    //   core vê `ponte == "ligada"` e só rearma, sem reabrir a leitura). Parada,
    //   a escolha fica guardada e é usada no próximo play (ver `usarModo`).
    if (ligado) {
      const cmd = {
        cmd: 'ligar' as const,
        modo: alvo,
        ...(alvo === 'real' ? { confirmacao: 'CONFIRMO' as const } : {}),
      };
      if (!enviar(cmd)) { onAviso('sem conexão com o core', true); return; }
      // Sem aviso de "modo: X" aqui: o selo do seletor E o texto "ordens reais"
      // já dizem isso. Três vezes a mesma informação na mesma barra é ruído.
    } else {
      aoEscolher(alvo);
      onAviso(`próximo "ligar" abre em ${alvo}`, alvo === 'real');
    }
    setPedindo(true);
    setTimeout(() => setPedindo(false), 1200);
  };

  const real = modo === 'real';
  return (
    <span className="nao-arrasta flex items-center gap-0.5 rounded-md border border-panel-border bg-bg p-0.5">
      {(['paper', 'real'] as const).map((m) => {
        const ativo = modo === m;
        const cor = ativo
          ? (m === 'real' ? 'bg-bad/15 text-bad' : 'bg-ok/15 text-ok')
          : 'text-panel-dim hover:text-panel-txt';
        return (
          <Tooltip
            key={m}
            className="nao-arrasta"
            texto={m === 'real'
              ? 'Modo REAL: manda ordem de verdade para a corretora. '
                + (ligado ? 'Troca na hora, sem parar a leitura do MT5.' : 'Vale a partir do próximo "ligar".')
              : 'Modo PAPER: lê o MT5 e decide, mas NUNCA manda ordem. '
                + 'É o modo para observar a estratégia sem risco.'}
          >
            <button
              type="button"
              data-testid={`modo-${m}`}
              data-ativo={ativo ? '1' : '0'}
              disabled={desabilitado}
              onClick={() => trocar(m)}
              className={`rounded px-2 py-[3px] text-[9.5px] font-semibold uppercase tracking-[.4px] transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${cor}`}
            >
              {m}
            </button>
          </Tooltip>
        );
      })}
      {real && (
        <span className="ml-1 font-mono text-[9px] text-bad/80" data-testid="modo-perigo">
          ordens reais
        </span>
      )}
    </span>
  );
}
