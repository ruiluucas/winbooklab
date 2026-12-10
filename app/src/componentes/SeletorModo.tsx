

import { useState } from 'react';
import { Tooltip } from './Tooltip';
import { enviar } from '../store/conexao';

export type Modo = 'paper' | 'real';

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
  ligado: boolean;
  desabilitado: boolean;
  onAviso: (texto: string, ruim?: boolean) => void;

  aoEscolher: (m: Modo) => void;
}) {
  const [pedindo, setPedindo] = useState(false);

  const trocar = (alvo: Modo) => {
    if (alvo === modo || pedindo) return;

    if (alvo === 'real' && !confirmaReal()) {
      onAviso('modo real cancelado', true);
      return;
    }

    if (ligado) {
      const cmd = {
        cmd: 'ligar' as const,
        modo: alvo,
        ...(alvo === 'real' ? { confirmacao: 'CONFIRMO' as const } : {}),
      };
      if (!enviar(cmd)) { onAviso('sem conexão com o core', true); return; }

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
