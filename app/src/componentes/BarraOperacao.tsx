// BarraOperacao.tsx — UM botão de operação, desenhado a partir do core.
//
// A tela não decide nada: `derivar` (nucleo/operacao.ts) lê `ponte` + `ativo` do
// push e diz o estado. `acao` diz o que o clique faz. Clique normal liga em
// PAPER; Shift+clique liga em REAL e exige a palavra CONFIRMO — acidente de
// mouse não pode virar ordem em conta real. O servidor também recusa.
import { useRef, useState } from 'react';
import { Tooltip } from './Tooltip';
import { derivar, acao, type MemoriaOperacao, type EstadoOperacao } from '../nucleo/operacao';
import { useMercado } from '../hooks/useMercado';
import { useConexao, enviar } from '../store/conexao';
import { COR, TEXTO, dicaDe, selOperacao, type Aviso } from './BarraOperacao.partes';

export function BarraOperacao() {
  const estadoConexao = useConexao((s) => s.estado);
  const dados = useMercado('status', selOperacao);
  const memoria = useRef<MemoriaOperacao>({ estado: 'desconhecido', rotulo: '—', erro: null, em: 0 });
  const [aviso, setAviso] = useState<Aviso | null>(null);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  const avisar = (texto: string, ruim = false) => {
    setAviso({ texto, ruim });
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => setAviso(null), 4000);
  };

  const ligado = estadoConexao === 'conectado';
  // Sem conexão não há estado: nada de "ligado" deduzido de dado velho.
  const op = ligado && dados.ponte !== null
    ? derivar({ ponte: dados.ponte, ativo: dados.ativo, ponteErro: dados.ponteErro }, Date.now(), memoria.current)
    : { estado: 'desconhecido' as EstadoOperacao, rotulo: '—', erro: null };

  const modo = op.estado === 'ligado' ? (dados.modo || 'paper') : 'paper';
  const real = op.estado === 'ligado' && dados.modo === 'real';

  const aoClicar = (ev: React.MouseEvent<HTMLButtonElement>) => {
    if (!ligado) { avisar('sem conexão com o core', true); return; }
    const a = acao(op.estado, ev.shiftKey);
    let confirmacao: 'CONFIRMO' | undefined;
    if (a.cmd === 'ligar' && a.modo === 'real') {
      const txt = window.prompt('MODO REAL: o robô vai enviar ordens de verdade.\nDigite CONFIRMO para continuar:');
      if ((txt || '').trim().toUpperCase() !== 'CONFIRMO') { avisar('modo real cancelado', true); return; }
      confirmacao = 'CONFIRMO';
    }
    if (!enviar({ ...a, ...(confirmacao ? { confirmacao } : {}) })) {
      avisar('sem conexão com o core', true);
      return;
    }
    if (a.cmd === 'ligar') {
      // Otimista SÓ na tela e por no máximo VALIDADE_MS: o push que chega logo
      // depois do envio ainda é o de antes do clique.
      Object.assign(memoria.current, { estado: 'ligando', rotulo: 'ligando', erro: null, em: Date.now() });
      avisar(`ligando em ${a.modo}…`, a.modo === 'real');
    } else {
      Object.assign(memoria.current, { estado: 'parado', em: 0 });
      avisar('parando…');
    }
  };

  const corLed = op.estado === 'ligado'
    ? (real ? 'bg-bad shadow-[0_0_7px_var(--color-bad)]' : 'bg-ok shadow-[0_0_7px_var(--color-ok)]')
    : op.estado === 'ligando' ? 'bg-warn' : op.estado === 'falhou' ? 'bg-bad' : 'bg-[#3a4256]';

  return (
    <span className="flex items-center gap-2">
      {aviso && (
        <span className={`nao-arrasta text-[10.5px] ${aviso.ruim ? 'text-bad' : 'text-ok'}`}>{aviso.texto}</span>
      )}
      <Tooltip texto={dicaDe(op, modo).join('\n')} className="nao-arrasta">
        <button
          type="button"
          id="btn-operacao"
          data-estado={op.estado}
          disabled={!ligado}
          onClick={aoClicar}
          aria-label={op.estado === 'ligado' ? 'Parar a operação' : 'Ligar a operação'}
          className={`${real ? 'real ' : ''}flex h-[26px] items-center gap-1.5 rounded-md border px-2.5 text-[11px] font-semibold uppercase tracking-[.4px] transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${COR[op.estado]}`}
        >
          <span className={`h-1.5 w-1.5 flex-none rounded-full ${corLed}`} />
          <svg viewBox="0 0 16 16" className="h-2.5 w-2.5 fill-current">
            {op.estado === 'ligado' || op.estado === 'ligando'
              ? <rect x="4" y="4" width="8" height="8" rx="1" />
              : <path d="M5 3l8 5-8 5z" />}
          </svg>
          <span data-testid="op-txt">{TEXTO[op.estado]}</span>
          <span data-testid="op-modo" className="font-mono text-[9.5px] font-normal text-panel-dim">{modo}</span>
        </button>
      </Tooltip>
    </span>
  );
}
