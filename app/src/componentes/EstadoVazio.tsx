

import type { LucideIcon } from 'lucide-react';

export type TomVazio = 'neutro' | 'warn' | 'bad' | 'ok';

export const TOM_VAZIO: Record<TomVazio, { titulo: string; anel: string; icone: string }> = {
  neutro: { titulo: 'text-panel-dim', anel: 'border-panel-border', icone: 'text-panel-dim/70' },
  warn: { titulo: 'text-warn', anel: 'border-warn/30', icone: 'text-warn/70' },
  bad: { titulo: 'text-bad', anel: 'border-bad/30', icone: 'text-bad/70' },
  ok: { titulo: 'text-ok', anel: 'border-ok/25', icone: 'text-ok/70' },
};

export function EstadoVazio({
  icone: Icone,
  titulo,
  texto,
  tom = 'neutro',
  papel = 'painel',
  acao,
  className = '',
  ...resto
}: {

  icone: LucideIcon;
  titulo: string;

  texto?: string;
  tom?: TomVazio;

  papel?: 'painel' | 'dica';
  acao?: { rotulo: string; aoClicar: () => void };
  className?: string;
} & React.HTMLAttributes<HTMLDivElement>) {
  const t = TOM_VAZIO[tom] ?? TOM_VAZIO.neutro;

  if (papel === 'dica') {
    return (
      <div
        data-tom={tom}
        className={`flex items-start gap-1.5 text-[11px] leading-snug ${t.titulo} ${className}`}
        {...resto}
      >
        <Icone className={`mt-[2px] h-3 w-3 flex-none ${t.icone}`} strokeWidth={2} aria-hidden />
        <span>
          {titulo}
          {texto ? <span className="ml-1 text-panel-dim">— {texto}</span> : null}
        </span>
      </div>
    );
  }

  return (
    <div
      data-tom={tom}
      className={`flex flex-col items-center justify-center gap-1.5 rounded-[10px] border ${t.anel} bg-panel/60 px-4 py-6 text-center ${className}`}
      {...resto}
    >
      <Icone className={`h-5 w-5 flex-none ${t.icone}`} strokeWidth={1.75} aria-hidden />
      <span className={`text-[11.5px] font-semibold ${t.titulo}`}>{titulo}</span>
      {texto ? <p className="max-w-[38ch] text-[10.5px] leading-snug text-panel-dim">{texto}</p> : null}
      {acao ? (
        <button
          type="button"
          onClick={acao.aoClicar}
          className="mt-1 rounded-full border border-panel-border bg-panel2 px-2.5 py-[2px] text-[10.5px] font-semibold text-panel-txt transition-colors hover:bg-panel-border/40"
        >
          {acao.rotulo}
        </button>
      ) : null}
    </div>
  );
}
