import type { ReactNode } from 'react';

/** Moldura do controle dentro do campo: input/select ocupam a largura toda. */
export function TemplateModal({ children }: { children: ReactNode }) {
  return <div className="mt-1.5 [&>input]:w-full [&>select]:w-full">{children}</div>;
}
