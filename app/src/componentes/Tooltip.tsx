// Tooltip.tsx — API pública do tooltip e as cascas de painel.
//
// O balão (portal + medição + clamp no viewport) vive em `Tooltip.balao.tsx`
// para caber na régua de 120 linhas. O porquê do portal está lá.
export { Tooltip, posicionar, MARGEM } from './Tooltip.balao';
import { Tooltip } from './Tooltip.balao';
import { useRef, type ReactNode } from 'react';

/** O `<span class="info" data-tip="…">i</span>` do original. */
export function Info({ texto, className = 'ml-1' }: { texto: string; className?: string }) {
  return (
    <Tooltip texto={texto} className={`${className} cursor-help`}>
      <span
        aria-label="informação"
        className="grid h-[13px] w-[13px] place-items-center rounded-full border border-panel-border font-mono text-[9px] font-bold text-panel-dim"
      >
        i
      </span>
    </Tooltip>
  );
}

/** Cabeçalho de painel: h2 + slot de controles à direita. */
export function CabecalhoPainel({ titulo, children }: { titulo: ReactNode; children?: ReactNode }) {
  return (
    <div className="mb-2.5 flex items-center gap-2">
      <h2 className="flex items-center text-[11px] font-semibold uppercase tracking-[.8px] text-panel-dim">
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
