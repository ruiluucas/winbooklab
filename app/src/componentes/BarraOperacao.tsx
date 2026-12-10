

import { useRef, useState } from 'react';
import { Play, Square } from 'lucide-react';
import { Tooltip } from './Tooltip';
import { derivar, type MemoriaOperacao, type EstadoOperacao } from '../nucleo/operacao';
import { useMercado } from '../hooks/useMercado';
import { useConexao, enviar } from '../store/conexao';
import { COR, TEXTO, dicaDe, selOperacao, type Aviso } from './BarraOperacao.partes';
import { SeletorModo, type Modo } from './SeletorModo';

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

  const op = ligado && dados.ponte !== null
    ? derivar({ ponte: dados.ponte, ativo: dados.ativo, ponteErro: dados.ponteErro }, Date.now(), memoria.current)
    : { estado: 'desconhecido' as EstadoOperacao, rotulo: '—', erro: null };

  const [preferido, setPreferido] = useState<Modo>('paper');
  const modo: Modo = op.estado === 'ligado' ? ((dados.modo === 'real') ? 'real' : 'paper') : preferido;
  const real = modo === 'real';

  const aoClicar = () => {
    if (!ligado) { avisar('sem conexão com o core', true); return; }

    const a = { cmd: op.estado === 'ligado' || op.estado === 'ligando' ? 'parar' as const : 'ligar' as const };
    if (!enviar(a.cmd === 'ligar'
      ? { cmd: 'ligar', modo, ...(modo === 'real' ? { confirmacao: 'CONFIRMO' as const } : {}) }
      : { cmd: 'parar' })) {
      avisar('sem conexão com o core', true);
      return;
    }
    if (a.cmd === 'ligar') {

      Object.assign(memoria.current, { estado: 'ligando', rotulo: 'ligando', erro: null, em: Date.now() });
      avisar(`ligando em ${modo}…`, real);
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
      <SeletorModo
        modo={modo}
        ligado={op.estado === 'ligado'}
        desabilitado={!ligado}
        onAviso={avisar}
        aoEscolher={setPreferido}
      />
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
          {}
          {op.estado === 'ligado' || op.estado === 'ligando'
            ? <Square className="h-2.5 w-2.5 flex-none" strokeWidth={2.5} aria-hidden />
            : <Play className="h-2.5 w-2.5 flex-none" strokeWidth={2.5} aria-hidden />}
          <span data-testid="op-txt">{TEXTO[op.estado]}</span>
        </button>
      </Tooltip>
    </span>
  );
}
