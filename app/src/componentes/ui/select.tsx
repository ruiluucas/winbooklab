// select.tsx — Select do shadcn (Radix), adaptado ao tema do app.
//
// POR QUE NÃO O <select> NATIVO
//   O nativo abre o menu do SISTEMA: no Electron/Linux ele ignora o tema
//   escuro, aparece com fonte e altura do GTK, e não aceita estilo nenhum. Num
//   painel de trading onde tudo é desenhado, o menu do sistema parece outro
//   programa. O Radix desenha a lista em portal, com o nosso tema.
//
//   Ganho de teclado que o nativo só tinha parcialmente: setas, Home/End,
//   busca por digitação (typeahead) e Escape — tudo do Radix.
//
// A API do app (`<Select valor aoMudar opcoes/>`) é preservada pelo wrapper no
// fim do arquivo: os 6 usos do CorpoConfig não mudam.
import * as SelectPrimitive from '@radix-ui/react-select';
import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

export const SelectRoot = SelectPrimitive.Root;
export const SelectGroup = SelectPrimitive.Group;
export const SelectValue = SelectPrimitive.Value;

function SelectTrigger({
  className,
  children,
  ...props
}: ComponentProps<typeof SelectPrimitive.Trigger>) {
  return (
    <SelectPrimitive.Trigger
      className={cn(
        'flex w-full items-center justify-between gap-2 rounded-md',
        'border border-panel-border bg-bg px-[9px] py-1.5',
        'font-mono text-[11.5px] text-panel-txt outline-none transition-colors',
        'hover:border-[#2e3a52] focus:border-accent',
        'disabled:cursor-not-allowed disabled:opacity-50',
        'data-[placeholder]:text-panel-dim/60',
        className,
      )}
      {...props}
    >
      {children}
      <SelectPrimitive.Icon asChild>
        <svg viewBox="0 0 10 6" className="h-1.5 w-2.5 flex-none fill-current opacity-60">
          <path d="M0 0l5 6 5-6z" />
        </svg>
      </SelectPrimitive.Icon>
    </SelectPrimitive.Trigger>
  );
}

/** A lista. `z-[9998]` fica abaixo do tooltip (9999) e acima do dialog (50). */
function SelectContent({
  className,
  children,
  position = 'popper',
  ...props
}: ComponentProps<typeof SelectPrimitive.Content>) {
  return (
    <SelectPrimitive.Portal>
      <SelectPrimitive.Content
        position={position}
        sideOffset={4}
        className={cn(
          'relative z-[9998] max-h-[300px] min-w-[8rem] overflow-hidden',
          'rounded-md border border-[#2e3a52] bg-[#1c2434] text-panel-txt',
          'shadow-[0_8px_24px_rgba(0,0,0,.55)]',
          position === 'popper' && 'w-[var(--radix-select-trigger-width)]',
          className,
        )}
        {...props}
      >
        <SelectPrimitive.Viewport className="p-1">{children}</SelectPrimitive.Viewport>
      </SelectPrimitive.Content>
    </SelectPrimitive.Portal>
  );
}

function SelectItem({ className, children, ...props }: ComponentProps<typeof SelectPrimitive.Item>) {
  return (
    <SelectPrimitive.Item
      className={cn(
        'relative flex cursor-pointer select-none items-center rounded-[5px]',
        'py-1.5 pl-6 pr-2 font-mono text-[11.5px] outline-none',
        'data-[highlighted]:bg-accent data-[highlighted]:text-white',
        'data-[disabled]:pointer-events-none data-[disabled]:opacity-50',
        className,
      )}
      {...props}
    >
      <span className="absolute left-1.5 grid h-3.5 w-3.5 place-items-center">
        <SelectPrimitive.ItemIndicator>
          <svg viewBox="0 0 12 12" className="h-3 w-3 fill-none stroke-current" strokeWidth="2" strokeLinecap="round">
            <path d="M2.5 6.5l2.5 2.5 4.5-5" />
          </svg>
        </SelectPrimitive.ItemIndicator>
      </span>
      <SelectPrimitive.ItemText>{children}</SelectPrimitive.ItemText>
    </SelectPrimitive.Item>
  );
}

export { SelectTrigger, SelectContent, SelectItem };
