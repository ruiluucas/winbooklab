

import { BellRing, RefreshCw, TriangleAlert, Unplug } from 'lucide-react';
import { useMercado } from '../hooks/useMercado';
import { useConexao } from '../store/conexao';
import type { MercadoState } from '../store/mercado';

interface Aviso {
  oculto: boolean;
  texto: string;
  ruim: boolean;

  tom?: 'bad' | 'warn' | 'ok';
  icone?: 'pluge' | 'carga' | 'alerta' | 'sino';
}

export function derivarAviso(
  conexao: string,
  ponte: boolean,
  ponteErro: string | null,
  /** Mantido por compatibilidade com os chamadores/testes: a mensagem de
   *  desconexão não cita mais endereço, porque o canal não é uma porta. */
  _url = '',
  semDadoS: number | null = null,
): Aviso {
  if (conexao === 'desconectado') {
    // O canal não é mais uma porta: é o anel em /dev/shm. Citar ws://<porta>
    // aqui manda a pessoa caçar um servidor WebSocket que não existe, e o
    // botão "usar 8765" reabre a mesma coisa que já falhou.
    return { oculto: false, texto: 'core desconectado — o canal é /dev/shm (anel do core); tentando de novo',
             ruim: true, tom: 'bad', icone: 'pluge' };
  }
  if (conexao === 'conectando') {
    return { oculto: false, texto: 'conectando ao core…', ruim: false,
             tom: 'warn', icone: 'carga' };
  }
  if (!ponte) {

    const motivo = ponteErro ? ` — ${ponteErro}` : '';
    return { oculto: false,
             texto: `MT5: sem leitura${motivo} · core conectando normalmente`,
             ruim: true, tom: 'bad', icone: 'alerta' };
  }

  if (semDadoS !== null && semDadoS >= 20) {
    const m = semDadoS >= 90 ? `${Math.round(semDadoS / 60)} min` : `${Math.round(semDadoS)} s`;
    const fechado = semDadoS >= 300;
    return {
      oculto: false,
      texto: fechado
        ? `mercado sem dado há ${m} · provável fechamento; religa sozinho na abertura`
        : `sem dado do book há ${m} · ponte ligada, aguardando o mercado`,
      ruim: !fechado,
      tom: fechado ? 'warn' : 'warn',
      icone: 'sino',
    };
  }
  return { oculto: true, texto: '', ruim: false, tom: 'ok' };
}

const selPonte = (s: MercadoState) => ({
  ponte: s.atual ? s.atual.ponte : false,
  erro: s.atual ? s.atual.ponteErro : null,
  semDado: s.atual ? s.atual.semDadoS : null,
});

export function FaixaAviso({ onConfig }: {
  onConfig: () => void;
}) {
  const conexao = useConexao((s) => s.estado);
  const { ponte, erro, semDado } = useMercado('status', selPonte);
  const a = derivarAviso(conexao, ponte, erro, '', semDado);
  const semCore = conexao === 'desconectado';

  return (
    <div
      id="aviso-ws"
      hidden={a.oculto}
      role="status"
      aria-live="polite"
      className={`flex items-center gap-2 border-b px-4 py-1 text-[11px] ${
        a.ruim ? 'border-bad/30 bg-bad/10 text-bad' : 'border-panel-border bg-panel2 text-panel-dim'
      }`}
    >
      {}
      {(() => {
        const Icone = a.icone === 'pluge' ? Unplug
          : a.icone === 'alerta' ? TriangleAlert
            : a.icone === 'sino' ? BellRing
              : RefreshCw;
        return <Icone className="h-3.5 w-3.5 flex-none" strokeWidth={2} aria-hidden />;
      })()}
      <span id="aviso-txt" className="min-w-0">{a.texto}</span>
      {semCore && (
        <span className="ml-auto flex flex-none items-center gap-1.5">
          <button
            type="button"
            onClick={onConfig}
            className="rounded border border-current/40 px-2 py-[1px] text-[10.5px] font-semibold uppercase tracking-[.4px] hover:bg-white/10"
          >
            ver stack
          </button>
        </span>
      )}
    </div>
  );
}
