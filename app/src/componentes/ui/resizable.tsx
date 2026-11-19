// resizable.tsx — painéis redimensionáveis (react-resizable-panels v4), no
// padrão do shadcn.
//
// POR QUE
//   O layout é fixo: `lg:grid-cols-[minmax(0,1fr)_320px]` para preço+livro e
//   `lg:grid-cols-[minmax(0,1fr)_340px]` para bookmap+lateral. Em tela grande
//   o operador talvez queira o bookmap maior e o livro menor e, hoje, não tem
//   como. Com painéis arrastáveis a divisão passa a ser dele.
//
//   A alça é FOCÁVEL e move com as setas do teclado (o pacote cuida disso),
//   então redimensionar não depende de mouse.
//
// ⚠️ A v4 RENOMEOU TUDO. O shadcn documenta `PanelGroup`/`PanelResizeHandle`
// (v2/v3); a v4 exporta `Group`/`Panel`/`Separator` e usa `orientation` no
// lugar de `direction`. Escrevi o wrapper na API da v4 — se alguém copiar um
// exemplo da doc do shadcn sem olhar a versão, não compila.
//
// SIZES: número = PIXELS, string sem unidade = PORCENTAGEM ("32" = 32%).
// É o detalhe que mais erra: `minSize={320}` é 320 px, `minSize="32"` é 32%.
import * as React from 'react';
import { GripVertical } from 'lucide-react';
import { Group, Panel, Separator } from 'react-resizable-panels';
import { cn } from '@/lib/utils';

/** Grupo. `orientation` default horizontal (lado a lado). */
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

/**
 * Alça. `withHandle` desenha o pega: sem ele a área é invisível e o operador
 * nunca descobre que pode arrastar.
 */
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
        // `data-separator`/estado vêm do pacote; o realce fica firme ao arrastar.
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
