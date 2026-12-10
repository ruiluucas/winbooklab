import type { ReactNode } from 'react';

export type Tom = 'neutro' | 'ok' | 'bad' | 'warn' | 'accent';

const TONS: Record<Tom, string> = {
  neutro: 'bg-panel2 text-panel-dim border-panel-border',
  ok: 'bg-ok/14 text-ok border-ok/35',
  bad: 'bg-bad/12 text-bad border-bad/35',
  warn: 'bg-warn/10 text-warn border-warn/30',
  accent: 'bg-accent/13 text-accent border-accent/35',
};

export function Badge({
  children,
  tom = 'neutro',
  className = '',
}: {
  children: ReactNode;
  tom?: Tom;
  className?: string;
}) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-[5px] border px-1.5 py-px font-mono text-[10px] font-semibold tracking-[.3px] ${TONS[tom]} ${className}`}
    >
      {children}
    </span>
  );
}

export function Ponto({ on, tom = 'ok' }: { on: boolean; tom?: 'ok' | 'bad' | 'warn' }) {
  const cor = !on
    ? 'bg-[#3a4256]'
    : tom === 'bad'
      ? 'bg-bad shadow-[0_0_7px_#e5484d]'
      : tom === 'warn'
        ? 'bg-warn'
        : 'bg-ok shadow-[0_0_7px_#2fbf71]';
  return <i className={`h-1.5 w-1.5 flex-none rounded-full ${cor}`} aria-hidden="true" />;
}
