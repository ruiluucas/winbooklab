

import { Info as InfoIcon } from 'lucide-react';
import type { LucideIcon } from 'lucide-react';
export { Tooltip, TooltipProvider } from './ui/tooltip';
import { Tooltip } from './ui/tooltip';
import { useRef, type ReactNode } from 'react';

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

export function CabecalhoPainel({ titulo, icone: Icone, children }: {
  titulo: ReactNode;

  icone?: LucideIcon;
  children?: ReactNode;
}) {
  return (
    <div className="mb-2.5 flex items-center gap-2">
      <h2 className="flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-[.7px] text-panel-dim">
        {Icone && <Icone className="h-3 w-3 flex-none opacity-80" strokeWidth={2} aria-hidden />}
        {titulo}
      </h2>
      <div className="ml-auto flex items-center gap-2">{children}</div>
    </div>
  );
}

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

export function useIdEstavel(prefixo: string) {
  const ref = useRef<string>('');
  if (!ref.current) ref.current = prefixo;
  return ref.current;
}
