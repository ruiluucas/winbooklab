// input.tsx / label.tsx — Input e Label do shadcn, adaptados ao tema do app.
//
// POR QUE SAIR DO <input> CRU
//   O `CorpoConfig` repetia as mesmas 6 classes em cada input
//   (`rounded-md border border-panel-border bg-bg px-[9px] py-1.5 font-mono
//   text-[11.5px] … focus:border-accent`). Duas cópias divergem na terceira.
//   Aqui a aparência do campo tem um dono só, e quem usa passa apenas o que é
//   específico (fonte, valor, placeholder).
//
//   `Label` do Radix existe por um motivo concreto: ele associa ao controle
//   mesmo quando o id vem de fora e trata o `htmlFor` no clique — inclusive em
//   elemento que não é <label> nativo. Mantém o `getByLabelText` dos testes.
import * as React from 'react';
import * as LabelPrimitive from '@radix-ui/react-label';
import { cn } from '@/lib/utils';

function Input({ className, type, ...props }: React.ComponentProps<'input'>) {
  return (
    <input
      type={type}
      className={cn(
        'rounded-md border border-panel-border bg-bg px-[9px] py-1.5',
        'text-[11.5px] text-panel-txt outline-none transition-colors',
        'placeholder:text-panel-dim/60 focus:border-accent',
        'disabled:cursor-not-allowed disabled:opacity-50',
        'aria-[invalid=true]:border-bad',
        className,
      )}
      {...props}
    />
  );
}

function Label({ className, ...props }: React.ComponentProps<typeof LabelPrimitive.Root>) {
  return (
    <LabelPrimitive.Root
      className={cn(
        'text-[12px] text-panel-txt select-none',
        // O Radix põe `data-disabled` no Root quando o alvo está desabilitado.
        'data-[disabled=true]:cursor-not-allowed data-[disabled=true]:opacity-60',
        className,
      )}
      {...props}
    />
  );
}

export { Input, Label };
