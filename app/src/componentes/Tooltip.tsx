// Tooltip.tsx — API pública do tooltip e as cascas de painel.
//
// O BALÃO AGORA É RADIX (shadcn). O `Tooltip.balao.tsx` fazia igual na mão —
// portal, medição, clamp no viewport, reancorar no scroll/resize, tudo para
// contornar `-webkit-app-region: drag` — e cada ajuste de layout reabria um
// bug diferente. O Radix resolve isso de fábrica (Floating UI), testado em
// produção. Ver `ui/tooltip.tsx` para o porquê completo.
//
// A API NÃO MUDOU: `<Tooltip texto="..." className="...">alvo</Tooltip>`.
// Os 11 componentes que usam continuam iguais; só o motor trocou.
import { Info as InfoIcon } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
export { Tooltip, TooltipProvider } from './ui/tooltip';
import { Tooltip } from './ui/tooltip';
import { useRef, type ReactNode } from 'react';

/** O `<span class="info" data-tip="…">i</span>` do original. */
/**
 * "Info" com ÍCONE de verdade, não a letra `i`.
 *
 * A letra em fonte mono dentro de um círculo imitava um ícone; ao lado de
 * ícones do lucide (traço 2, viewBox 24) ficava claramente de fora da
 * linguagem visual. `Info` do lucide tem o mesmo papel sem falsificar.
 */
export function Info({ texto, className = 'ml-1' }: { texto: string; className?: string }) {
  return (
    <Tooltip texto={texto} className={`${className} cursor-help`}>
      <InfoIcon
        aria-label="informação"
        className="h-[13px] w-[13px] text-panel-dim"
        strokeWidth={2}
      />
    </Tooltip>
  );
}

/** Cabeçalho de painel: ícone + h2 + slot de controles à direita. */
export function CabecalhoPainel({ titulo, icone: Icone, children }: {
  titulo: ReactNode;
  /** Ícone do lucide. Opcional: nem todo painel tem um símbolo óbvio. */
  icone?: LucideIcon;
  children?: ReactNode;
}) {
  return (
    <div className="mb-2.5 flex items-center gap-2">
      <h2 className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[.8px] text-panel-dim">
        {Icone && <Icone className="h-3 w-3 flex-none opacity-80" strokeWidth={2} aria-hidden />}
        {titulo}
      </h2>
      <div className="ml-auto flex items-center gap-2">{children}</div>
    </div>
  );
}

/**
 * Casca de painel. Repassa props extras do <section> — sem isso um
 * `data-testid` passado pelo pai era silenciosamente descartado e o teste E2E
 * não achava o elemento (foi o caso do painel-preco).
 */
export function Painel({ children, className = '', ...resto }:
  { children: ReactNode; className?: string } & React.HTMLAttributes<HTMLElement>) {
  return (
    <section
      className={`min-w-0 rounded-[10px] border border-panel-border bg-panel p-3.5 ${className}`}
      {...resto}
    >
      {children}
    </section>
  );
}

/** Id estável para <label htmlFor>, sem depender de useId() no componente pai. */
export function useIdEstavel(prefixo: string) {
  const ref = useRef<string>('');
  if (!ref.current) ref.current = prefixo;
  return ref.current;
}
