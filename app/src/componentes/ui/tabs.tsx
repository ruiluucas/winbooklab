// tabs.tsx — Tabs do shadcn (Radix), adaptado ao tema do app.
//
// POR QUE SAIR DOS BOTÕES FEITOS À MÃO
//   O seletor de timeframe do gráfico (`15s / 1 min / 5 min`) e o de janela do
//   bookmap são fileiras de botões com `onClick` e uma classe condicional. Isso
//   funciona no mouse e é ruim no teclado: não há seta, não há
//   `role=tablist`/`tab`, e o leitor de tela anuncia "botão", não "aba 2 de 3".
//
//   O Radix entrega navegação por setas, Home/End, `aria-selected` e a
//   relação tab↔painel. A aparência continua nossa.
import * as React from 'react';
import * as TabsPrimitive from '@radix-ui/react-tabs';
import { cn } from '@/lib/utils';

export const Tabs = TabsPrimitive.Root;

function TabsList({ className, ...props }: React.ComponentProps<typeof TabsPrimitive.List>) {
  return (
    <TabsPrimitive.List
      className={cn(
        'inline-flex items-center gap-0.5 rounded-md border border-panel-border bg-bg p-0.5',
        className,
      )}
      {...props}
    />
  );
}

function TabsTrigger({ className, ...props }: React.ComponentProps<typeof TabsPrimitive.Trigger>) {
  return (
    <TabsPrimitive.Trigger
      className={cn(
        'rounded px-2 py-[3px] text-[10.5px] transition-colors outline-none',
        'text-panel-dim hover:text-panel-txt',
        // Ativa: o mesmo realce do botão de timeframe de antes.
        'data-[state=active]:bg-panel2 data-[state=active]:text-panel-txt',
        'focus-visible:ring-1 focus-visible:ring-accent',
        'disabled:cursor-not-allowed disabled:opacity-40',
        className,
      )}
      {...props}
    />
  );
}

function TabsContent({ className, ...props }: React.ComponentProps<typeof TabsPrimitive.Content>) {
  return (
    <TabsPrimitive.Content className={cn('outline-none', className)} {...props} />
  );
}

export { TabsList, TabsTrigger, TabsContent };
