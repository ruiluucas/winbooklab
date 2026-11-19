import { useCallback, useId, useRef, useState, type ReactNode } from 'react';

/**
 * Tooltip de CSS puro. `texto` aceita quebras de linha — 1ª linha vira título,
 * 2ª subtítulo e o resto detalhe, a mesma convenção do mostraTip() do app.js.
 * Abre em hover e em foco de teclado. Posiciona a partir da direita do alvo e
 * ancora em left-1/2, então um alvo colado na borda esquerda ainda enxerga.
 */
export function Tooltip({
  texto,
  children,
  className = '',
}: {
  texto: string;
  children: ReactNode;
  className?: string;
}) {
  const id = useId();
  const [aberto, setAberto] = useState(false);
  const fechar = useCallback(() => setAberto(false), []);
  const linhas = texto.split('\n').map((l) => l.trim()).filter(Boolean);
  const classe = (i: number) =>
    i === 0
      ? 'mb-[3px] text-[12px] font-semibold text-panel-txt'
      : i === 1
        ? 'mb-1.5 border-b border-[#2e3a52]/70 pb-1.5 font-mono text-[10px] text-accent'
        : 'text-[10.5px] leading-normal text-panel-dim';

  return (
    <span
      className={`relative inline-flex ${className}`}
      tabIndex={0}
      aria-describedby={aberto ? id : undefined}
      onMouseEnter={() => setAberto(true)}
      onMouseLeave={fechar}
      onFocus={() => setAberto(true)}
      onBlur={fechar}
      onKeyDown={(e) => {
        if (e.key === 'Escape') fechar();
      }}
    >
      {children}
      {aberto && (
        <span
          id={id}
          role="tooltip"
          className="pointer-events-none absolute left-1/2 top-full z-[600] mt-2 block w-max max-w-[300px] -translate-x-1/2 whitespace-normal rounded-[7px] border border-[#2e3a52] bg-[#1c2434] px-[11px] py-2 text-left text-[11px] leading-normal shadow-[0_8px_24px_rgba(0,0,0,.55)]"
        >
          {linhas.map((l, i) => (
            <span key={i} className={`block ${classe(i)}`}>
              {l}
            </span>
          ))}
        </span>
      )}
    </span>
  );
}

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

/** O `.panel` do original: caixa com borda sobre o fundo escuro. */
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
