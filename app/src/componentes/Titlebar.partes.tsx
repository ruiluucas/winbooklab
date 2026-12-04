// Titlebar.partes — pílula de estado, botão de janela e o selector das pílulas.
//
// Vivem fora do Titlebar porque são desenho puro: nenhum dos dois tem estado
// próprio, e o React só os recria quando a pílula muda de texto (status 1 Hz).
//
// ÍCONES DO LUCIDE (04/12/2026 — pedido do dono: "falta mais ícones no app",
// e o lugar escolhido foi a barra de título)
//   Até aqui esta barra era ponto + texto, e os botões de janela eram `<svg>`
//   com coordenadas escritas à mão em 12/16 px. O `lucide-react` estava no
//   `package.json` desde o começo e não era usado em lugar NENHUM do app.
//
//   Ícone dentro de pílula é DECORATIVO: o texto ("conectado", "sessão") já
//   nomeia o estado. Por isso `aria-hidden` — sem ele o leitor de tela fala o
//   estado duas vezes ("cabo conectado conectado").
//
//   Nos botões de janela o ícone É o conteúdo, então o nome acessível continua
//   vindo do `aria-label`, que já existia.
import { Cable, Activity, Minus, Square, Copy, X } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
import { Ponto } from './Badge';
import { Tooltip } from './Tooltip';
import type { MercadoState } from '../store/mercado';

/** Ícone da pílula por identificador. Chave desconhecida = sem ícone. */
const ICONE_DA_PILULA: Record<string, LucideIcon> = {
  ws: Cable,
  sessao: Activity,
};

export function Pilula({ on, warn, rotulo, texto, k }: {
  on: boolean;
  warn?: boolean;
  rotulo: string;
  texto: string;
  /** identificador estável para o smoke E2E (ex.: "ws", "sessao") */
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

/**
 * Botão da barra de janela. O ícone vem do lucide — antes era um `<path>` com
 * coordenadas à mão, que ninguém mantinha e que mudava de espessura a cada
 * edição.
 */
export function BotaoJanela({ icone, titulo, fechar, aoClicar }: {
  /** `min` | `max` | `rest` (janela maximizada) | `fechar` */
  icone: 'min' | 'max' | 'rest' | 'fechar';
  titulo: string;
  fechar?: boolean;
  aoClicar: () => void;
}) {
  const Icone: LucideIcon = icone === 'min'
    ? Minus
    : icone === 'rest' ? Copy : icone === 'fechar' ? X : Square;
  // `Copy` (restaurar) tem traço grosso em 14 px; 1.6 compensa.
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
