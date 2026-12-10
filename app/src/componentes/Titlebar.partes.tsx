

import { Cable, Activity, Minus, Square, Copy, X } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { Ponto } from './Badge';
import { Tooltip } from './Tooltip';
import type { MercadoState } from '../store/mercado';

const ICONE_DA_PILULA: Record<string, LucideIcon> = {
  ws: Cable,
  sessao: Activity,
};

export function Pilula({ on, warn, rotulo, texto, k }: {
  on: boolean;
  warn?: boolean;
  rotulo: string;
  texto: string;

  k: string;
}) {
  const Icone = ICONE_DA_PILULA[k];
  return (
    <Tooltip texto={texto}>
      <span
        data-k={k}
        className={`flex h-[22px] items-center gap-1.5 rounded-full border px-2.5 text-[10.5px] font-medium ${
          on ? 'border-[#2a3f63] text-panel-txt' : 'border-panel-border text-panel-dim'
        }`}
      >
        <Ponto on={on} tom={warn ? 'warn' : 'ok'} />
        {Icone && (
          <Icone
            aria-hidden
            className={`h-3 w-3 flex-none ${on ? 'opacity-80' : 'opacity-55'}`}
            strokeWidth={2}
          />
        )}
        {rotulo}
      </span>
    </Tooltip>
  );
}

export function BotaoJanela({ icone, titulo, fechar, aoClicar }: {

  icone: 'min' | 'max' | 'rest' | 'fechar';
  titulo: string;
  fechar?: boolean;
  aoClicar: () => void;
}) {
  const Icone: LucideIcon = icone === 'min'
    ? Minus
    : icone === 'rest' ? Copy : icone === 'fechar' ? X : Square;

  const traco = icone === 'rest' ? 1.6 : 2;

  return (
    <button
      type="button"
      title={titulo}
      aria-label={titulo}
      onClick={aoClicar}
      className={`nao-arrasta grid h-8 w-9 place-items-center rounded-md text-panel-dim transition-colors hover:text-panel-txt ${
        fechar ? 'hover:bg-bad hover:text-white' : 'hover:bg-panel2'
      }`}
    >
      <Icone className="h-3.5 w-3.5" strokeWidth={traco} />
    </button>
  );
}

export const selPilulas = (s: MercadoState) => ({
  ponte: s.atual ? s.atual.ponte : null,
  ativo: s.atual ? s.atual.ativo : null,
});
