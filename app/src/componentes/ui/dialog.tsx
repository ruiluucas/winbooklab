// dialog.tsx — Dialog do shadcn (Radix), adaptado ao tema do app.
//
// POR QUE TROCAR O NOSSO
//   `Dialogo.tsx` tinha `useEsc` + `FundoModal` feitos na mão, e o modal real
//   acumulava as responsabilidades: Esc, devolver o foco, clique no fundo,
//   sticky header/footer, max-height e overflow. O Radix entrega de fábrica:
//     - Esc fecha e o FOCO VOLTA ao elemento que abriu (o nosso tentava);
//     - foco preso dentro do dialog (o nosso não fazia — Tab escapava);
//     - clique no fundo fecha, clique dentro não (o nosso fazia à mão);
//     - `aria-modal`, `role=dialog` e o rótulo ligados corretamente.
//
// O QUE MANTEMOS
//   Cores do painel (`panel`, `panel-border`, `panel-txt`) em vez das variáveis
//   `background`/`foreground` do shadcn: o app tem tema próprio.
import * as DialogPrimitive from '@radix-ui/react-dialog';
import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

export const Dialog = DialogPrimitive.Root;
export const DialogTrigger = DialogPrimitive.Trigger;
export const DialogClose = DialogPrimitive.Close;

/** Fundo escurecido. `z-50` fica abaixo do tooltip (9999) de propósito. */
function DialogOverlay({ className, ...props }: ComponentProps<typeof DialogPrimitive.Overlay>) {
  return (
    <DialogPrimitive.Overlay
      className={cn(
        'fixed inset-0 z-50 bg-black/60 backdrop-blur-[2px]',
        // O Radix monta/desmonta: a animação roda nos dois sentidos.
        'data-[state=open]:animate-in data-[state=closed]:animate-out',
        className,
      )}
      {...props}
    />
  );
}

/**
 * Conteúdo. `max-h` + `overflow-auto` preservam o comportamento do modal
 * antigo (560 px de largura, rolando por dentro quando passa da tela).
 */
function DialogContent({ className, children, ...props }: ComponentProps<typeof DialogPrimitive.Content>) {
  return (
    <DialogPrimitive.Portal>
      <DialogOverlay />
      <DialogPrimitive.Content
        className={cn(
          'fixed left-1/2 top-1/2 z-50 -translate-x-1/2 -translate-y-1/2',
          'max-h-[calc(100vh-80px)] w-[min(560px,100%)] overflow-auto',
          'rounded-xl border border-panel-border bg-panel text-panel-txt',
          'shadow-[0_24px_70px_rgba(0,0,0,.65)]',
          className,
        )}
        {...props}
      >
        {children}
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  );
}

function DialogHeader({ className, ...props }: ComponentProps<'div'>) {
  return (
    <div
      className={cn(
        'sticky top-0 z-10 flex items-center justify-between rounded-t-xl',
        'border-b border-panel-border bg-panel px-[18px] py-3.5',
        className,
      )}
      {...props}
    />
  );
}

function DialogFooter({ className, ...props }: ComponentProps<'div'>) {
  return (
    <div
      className={cn(
        'sticky bottom-0 flex justify-end gap-2 rounded-b-xl',
        'border-t border-panel-border bg-panel px-[18px] py-3.5',
        className,
      )}
      {...props}
    />
  );
}

/** Título. O Radix já liga ao `aria-labelledby` do Content — não precisa id. */
function DialogTitle({ className, ...props }: ComponentProps<typeof DialogPrimitive.Title>) {
  return (
    <DialogPrimitive.Title
      className={cn('text-[13px] font-semibold uppercase tracking-[.7px]', className)}
      {...props}
    />
  );
}

/** Descrição: obrigatória para leitor de tela quando há texto explicativo. */
function DialogDescription({ className, ...props }: ComponentProps<typeof DialogPrimitive.Description>) {
  return <DialogPrimitive.Description className={cn('text-[11px] text-panel-dim', className)} {...props} />;
}

export {
  DialogContent, DialogHeader, DialogFooter, DialogTitle, DialogDescription, DialogOverlay,
};
