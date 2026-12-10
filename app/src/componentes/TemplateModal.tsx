import type { ReactNode } from 'react';

export function TemplateModal({ children }: { children: ReactNode }) {
  return <div className="mt-1.5 [&>input]:w-full [&>select]:w-full">{children}</div>;
}
