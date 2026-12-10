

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

        'data-[disabled=true]:cursor-not-allowed data-[disabled=true]:opacity-60',
        className,
      )}
      {...props}
    />
  );
}

export { Input, Label };
