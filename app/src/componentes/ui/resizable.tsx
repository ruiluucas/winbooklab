

import * as React from 'react';
import { GripVertical } from 'lucide-react';
import { Group, Panel, Separator } from 'react-resizable-panels';
import { cn } from '@/lib/utils';

function GrupoPainel({ className, orientation = 'horizontal', ...props }: React.ComponentProps<typeof Group>) {
  return (
    <Group
      orientation={orientation}
      className={cn('flex h-full min-h-0 w-full', className)}
      {...props}
    />
  );
}

function Painel({ className, ...props }: React.ComponentProps<typeof Panel>) {
  return <Panel className={cn('min-h-0 min-w-0', className)} {...props} />;
}

function AlcaPainel({
  className,
  withHandle = true,
  ...props
}: React.ComponentProps<typeof Separator> & { withHandle?: boolean }) {
  return (
    <Separator
      className={cn(
        'group relative flex w-1.5 items-center justify-center bg-transparent',
        'transition-colors hover:bg-accent/30',

        'data-[dragging=true]:bg-accent/50 aria-[orientation=vertical]:w-1.5',
        className,
      )}
      {...props}
    >
      {withHandle && (
        <div className="z-10 flex h-4 w-[9px] items-center justify-center rounded-sm border border-panel-border bg-panel2">
          <GripVertical className="h-2.5 w-2.5 text-panel-dim" />
        </div>
      )}
    </Separator>
  );
}

export { GrupoPainel, Painel, AlcaPainel };
