

import * as TooltipPrimitive from '@radix-ui/react-tooltip';
import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

export const TooltipProvider = TooltipPrimitive.Provider;

function BalaoTooltip({ className, sideOffset = 8, side = 'bottom', ...props }: React.ComponentProps<
  typeof TooltipPrimitive.Content
>) {
  return (
    <TooltipPrimitive.Portal>
      <TooltipPrimitive.Content
        side={side}
        sideOffset={sideOffset}
        collisionPadding={8}
        avoidCollisions
        sticky="always"
        className={cn(
          'z-[9999] w-max max-w-[300px] whitespace-normal rounded-[7px] border border-[#2e3a52]',
          'bg-[#1c2434] px-[11px] py-2 text-left text-[11px] leading-normal text-panel-txt',
          'shadow-[0_8px_24px_rgba(0,0,0,.55)]',
          className,
        )}
        {...props}
      />
    </TooltipPrimitive.Portal>
  );
}

function Linhas({ texto }: { texto: string }) {
  const linhas = texto.split('\n').map((l) => l.trim()).filter(Boolean);
  const classe = (i: number) =>
    i === 0
      ? 'mb-[3px] text-[12px] font-semibold text-panel-txt'
      : i === 1
        ? 'mb-1.5 border-b border-[#2e3a52]/70 pb-1.5 font-mono text-[10px] text-accent'
        : 'text-[10.5px] leading-normal text-panel-dim';
  return (
    <>
      {linhas.map((l, i) => (
        <span key={i} className={cn('block', classe(i))}>{l}</span>
      ))}
    </>
  );
}

export function Tooltip({
  texto,
  children,
  className,
}: {
  texto: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <TooltipPrimitive.Root delayDuration={150}>
      <TooltipPrimitive.Trigger asChild className={cn('nao-arrasta', className)}>
        {children}
      </TooltipPrimitive.Trigger>
      <BalaoTooltip>
        <Linhas texto={texto} />
      </BalaoTooltip>
    </TooltipPrimitive.Root>
  );
}
