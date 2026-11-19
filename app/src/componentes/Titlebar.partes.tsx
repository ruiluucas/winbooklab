// Titlebar.partes — pílula de estado, botão de janela e o selector das pílulas.
//
// Vivem fora do Titlebar porque são desenho puro: nenhum dos dois tem estado
// próprio, e o React só os recria quando a pílula muda de texto (status 1 Hz).
import { Ponto } from './Badge';
import { Tooltip } from './Tooltip';
import type { MercadoState } from '../store/mercado';

export function Pilula({ on, warn, rotulo, texto, k }: {
  on: boolean;
  warn?: boolean;
  rotulo: string;
  texto: string;
  /** identificador estável para o smoke E2E (ex.: "ws", "sessao") */
  k: string;
}) {
  return (
    <Tooltip texto={texto}>
      <span
        data-k={k}
        className={`flex h-[22px] items-center gap-1.5 rounded-full border px-2.5 text-[10.5px] font-medium ${
          on ? 'border-[#2a3f63] text-panel-txt' : 'border-panel-border text-panel-dim'
        }`}
      >
        <Ponto on={on} tom={warn ? 'warn' : 'ok'} />
        {rotulo}
      </span>
    </Tooltip>
  );
}

export function BotaoJanela({ d, titulo, fechar, aoClicar }: {
  d: string;
  titulo: string;
  fechar?: boolean;
  aoClicar: () => void;
}) {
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
      <svg viewBox="0 0 12 12" className="h-3 w-3 fill-none stroke-current [stroke-linecap:round]">
        <path d={d} />
      </svg>
    </button>
  );
}

export const selPilulas = (s: MercadoState) => ({
  ponte: s.atual ? s.atual.ponte : null,
  ativo: s.atual ? s.atual.ativo : null,
});
