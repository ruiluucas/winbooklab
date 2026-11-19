import { useLayoutEffect, useRef, type ReactNode } from 'react';

/**
 * Fecha o dialog ao apertar Esc e devolve o foco ao elemento anterior.
 * useLayoutEffect para o Esc valer no mesmo frame em que o dialog aparece
 * (o listener de keydown do vanilla estava sempre montado; aqui não está).
 */
export function useEsc(aberto: boolean, aoFechar: () => void) {
  const ref = useRef<HTMLDivElement>(null);
  useLayoutEffect(() => {
    if (!aberto) return;
    const antes = document.activeElement as HTMLElement | null;
    ref.current?.querySelector<HTMLElement>('input, select, textarea, button')?.focus();
    const tecla = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        e.stopPropagation();
        aoFechar();
      }
    };
    document.addEventListener('keydown', tecla);
    return () => {
      document.removeEventListener('keydown', tecla);
      antes?.focus?.();
    };
  }, [aberto, aoFechar]);
  return ref;
}

/** Máscara escura: só fecha se o clique começou e terminou nela (arrastar não fecha). */
export function FundoModal({ children, onFechar }: { children: ReactNode; onFechar: () => void }) {
  const comecouNoFundo = useRef(false);
  return (
    <div
      className="fixed inset-0 z-[400] flex items-center justify-center bg-[rgba(5,8,13,.72)] p-6 backdrop-blur-[3px]"
      onMouseDown={(e) => {
        comecouNoFundo.current = e.target === e.currentTarget;
      }}
      onClick={(e) => {
        if (comecouNoFundo.current && e.target === e.currentTarget) onFechar();
      }}
      data-testid="modal-fundo"
    >
      {children}
    </div>
  );
}
