// Tooltip.tsx — tooltip flutuante anexado ao body, com posição medida.
//
// POR QUE NÃO É CSS PURO (o que quebrou na migração)
//   1. `position: absolute` dentro da titlebar ficava PRESO no `header`: o
//      `overflow` e o contexto de empilhamento do `-webkit-app-region: drag`
//      cortavam o balão — ele simplesmente não aparecia.
//   2. `top-full left-1/2 -translate-x-1/2` não tem como saber a borda da tela:
//      tooltip de elemento colado à direita/direita vazava para fora da janela.
//   3. `-webkit-app-region: drag` no pai torna a área "não clicável" e o
//      mouseleave não chega de forma confiável — o balão grudava aberto.
//
// SOLUÇÃO: portal para o `body` + medição real (getBoundingClientRect) +
// clamp no viewport, igual ao `mostraTip()` do renderer vanilla. Reposiciona no
// scroll e no resize para não descolar do alvo.
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState, type ReactNode } from 'react';
import { createPortal } from 'react-dom';

export const MARGEM = 8;

/** Calcula left/top do balão a partir do alvo, preso ao viewport. */
export function posicionar(
  alvo: DOMRect, largura: number, altura: number, vw: number, vh: number,
): { left: number; top: number } {
  let left = alvo.left + alvo.width / 2 - largura / 2;
  left = Math.max(MARGEM, Math.min(left, vw - largura - MARGEM));
  let top = alvo.bottom + MARGEM;
  // Não cabe embaixo? Vai para cima do alvo.
  if (top + altura > vh - MARGEM) top = Math.max(MARGEM, alvo.top - altura - MARGEM);
  return { left, top };
}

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
  const alvoRef = useRef<HTMLSpanElement>(null);
  const balaoRef = useRef<HTMLDivElement>(null);
  const [aberto, setAberto] = useState(false);
  const [pos, setPos] = useState<{ left: number; top: number } | null>(null);

  const linhas = texto.split('\n').map((l) => l.trim()).filter(Boolean);
  const classe = (i: number) =>
    i === 0
      ? 'mb-[3px] text-[12px] font-semibold text-panel-txt'
      : i === 1
        ? 'mb-1.5 border-b border-[#2e3a52]/70 pb-1.5 font-mono text-[10px] text-accent'
        : 'text-[10.5px] leading-normal text-panel-dim';

  const fechar = useCallback(() => setAberto(false), []);

  // Medir DEPOIS de montar: offsetWidth já respeita o max-width do balão.
  useLayoutEffect(() => {
    if (!aberto) { setPos(null); return; }
    const alvo = alvoRef.current?.getBoundingClientRect();
    const balao = balaoRef.current;
    if (!alvo || !balao) return;
    setPos(posicionar(alvo, balao.offsetWidth, balao.offsetHeight, window.innerWidth, window.innerHeight));
  }, [aberto]);

  // Reancorar: sem isso o balão descola do alvo quando a página rola.
  useEffect(() => {
    if (!aberto) return;
    const reancora = () => {
      const alvo = alvoRef.current?.getBoundingClientRect();
      const balao = balaoRef.current;
      if (!alvo || !balao) return;
      setPos(posicionar(alvo, balao.offsetWidth, balao.offsetHeight, window.innerWidth, window.innerHeight));
    };
    window.addEventListener('scroll', reancora, true);
    window.addEventListener('resize', reancora);
    return () => {
      window.removeEventListener('scroll', reancora, true);
      window.removeEventListener('resize', reancora);
    };
  }, [aberto]);

  return (
    <span
      ref={alvoRef}
      className={`relative inline-flex ${className}`}
      tabIndex={0}
      aria-describedby={aberto ? id : undefined}
      onMouseEnter={() => setAberto(true)}
      onMouseLeave={fechar}
      onFocus={() => setAberto(true)}
      onBlur={fechar}
      onKeyDown={(e) => { if (e.key === 'Escape') fechar(); }}
    >
      {children}
      {aberto && createPortal(
        <div
          ref={balaoRef}
          id={id}
          role="tooltip"
          style={{
            position: 'fixed',
            left: pos ? pos.left : -9999,
            top: pos ? pos.top : -9999,
          }}
          className="pointer-events-none z-[9999] block w-max max-w-[300px] whitespace-normal rounded-[7px] border border-[#2e3a52] bg-[#1c2434] px-[11px] py-2 text-left text-[11px] leading-normal text-panel-txt shadow-[0_8px_24px_rgba(0,0,0,.55)]"
        >
          {linhas.map((l, i) => (
            <span key={i} className={`block ${classe(i)}`}>{l}</span>
          ))}
        </div>,
        document.body,
      )}
    </span>
  );
}
