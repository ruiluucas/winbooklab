// scroll-area.tsx — ScrollArea do shadcn (Radix), adaptado ao tema do app.
//
// POR QUE
//   Os painéis de log e trades usam `overflow-auto`, que entrega a barra do
//   Chromium dentro do elemento — e a barra do Chromium, dentro de um painel
//   escuro, é aquele trilho claro de 15 px. O `styles.css` já estiliza
//   `::-webkit-scrollbar` no documento, mas isso não resolve o elemento com
//   scroll próprio nem o caso do track aparecendo sobre o conteúdo.
//
//   O Radix desenha a barra como elemento próprio (uma div posicionada), então
//   ela tem estilo consistente, não ocupa largura do conteúdo e não depende de
//   pseudo-elemento de engine.
//
// O `ScrollArea` do shadcn usa `ScrollAreaPrimitive.Type` (só vertical por
// padrão aqui). O horizontal existe atrás de prop quando precisar.
import * as ScrollAreaPrimitive from '@radix-ui/react-scroll-area';
import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

/** Barra: polegar discreto, some quando ocioso (Radix controla por estado). */
function ScrollBar({
  className,
  orientation = 'vertical',
  ...props
}: ComponentProps<typeof ScrollAreaPrimitive.ScrollAreaScrollbar>) {
  return (
    <ScrollAreaPrimitive.ScrollAreaScrollbar
      orientation={orientation}
      className={cn(
        'flex touch-none select-none transition-colors',
        orientation === 'vertical' && 'h-full w-[9px] border-l border-l-transparent p-[1px]',
        orientation === 'horizontal' && 'h-[9px] flex-col border-t border-t-transparent p-[1px]',
        className,
      )}
      {...props}
    >
      <ScrollAreaPrimitive.ScrollAreaThumb
        className="relative flex-1 rounded-full bg-[#3a4256] hover:bg-[#4d5872]"
      />
    </ScrollAreaPrimitive.ScrollAreaScrollbar>
  );
}

/**
 * `tipo="always"` mantém a barra visível mesmo ociosa. O padrão do Radix
 * (`hover`) esconde a barra quando o mouse sai — em painel de log isso é
 * confuso, porque some a única pista de que há mais conteúdo. Preferimos
 * "sempre", com polegar discreto.
 */
function ScrollArea({
  className,
  children,
  tipo = 'always',
  ...props
}: ComponentProps<typeof ScrollAreaPrimitive.Root> & { tipo?: 'always' | 'hover' | 'scroll' | 'auto' }) {
  return (
    <ScrollAreaPrimitive.Root
      type={tipo}
      className={cn('relative overflow-hidden', className)}
      {...props}
    >
      <ScrollAreaPrimitive.Viewport className="h-full w-full rounded-[inherit]">
        {children}
      </ScrollAreaPrimitive.Viewport>
      <ScrollBar />
      <ScrollAreaPrimitive.Corner />
    </ScrollAreaPrimitive.Root>
  );
}

export { ScrollArea, ScrollBar };
