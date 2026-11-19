// tooltip.tsx — Tooltip do shadcn (Radix + Tailwind), adaptado ao tema do app.
//
// POR QUE TROCAR O NOSSO PELO DO RADIX
//   O `Tooltip.balao.tsx` que eu escrevi resolvia na mão o que o Radix resolve
//   de fábrica, e cada bug voltava por um caminho novo:
//     1. `position: absolute` dentro da titlebar ficava preso no `header`
//        (`-webkit-app-region: drag` cria contexto de empilhamento + overflow);
//     2. precisão de clamp no viewport e reposicionar no scroll/resize
//        (~30 linhas de efeito que eu tinha que acertar em toda mudança);
//     3. `mouseleave` não chega confiável em área `drag` → balão grudava aberto.
//   O Radix usa Portal + Floating UI: colisão, reposicionamento e o "não
//   grudar" são responsabilidade dele, testada em produção por muita gente.
//
// O QUE FOI MANTIDO (não é estilo, é contrato do app)
//   - `texto` é uma string com `\n`: primeira linha vira título, segunda vira
//     subtítulo mono em accent (linha divisória), o resto é corpo. Onze
//     componentes passam texto assim; mudar para `children` quebraria todos.
//   - cores do painel (`panel`, `panel-txt`, `panel-dim`, `accent`) em vez das
//     variáveis `popover` do shadcn: o app tem tema próprio e o balão precisa
//     parecer parte da UI, não um pedaço de outro design system.
import * as TooltipPrimitive from '@radix-ui/react-tooltip';
import type { ReactNode } from 'react';
import { cn } from '@/lib/utils';

/** Provider — uma vez no topo da árvore (Radix exige para delay/portal). */
export const TooltipProvider = TooltipPrimitive.Provider;

/**
 * Balão. `sideOffset` 8 = a MARGEM de antes.
 *
 * POR QUE `avoidCollisions` E `sticky="always"`
 *   Medido no smoke (Electron): o balão às vezes saía com `top: -245` — acima
 *   do topo da janela, invisível. O Radix escolhe o lado por espaço, e com o
 *   alvo perto do topo ele decidir "em cima" e não ter para onde ir. As duas
 *   props juntas forçam:
 *     - `avoidCollisions` (padrão true, mas explícito): inverte o lado quando
 *       não cabe;
 *     - `sticky="always"`: mantém o balão colado à borda em vez de sair da
 *       tela quando o alvo está no limite.
 *   `collisionPadding` 8 é o clamp que antes eu fazia com Math.min/Math.max.
 *
 *   O fallback `bottom` em `side`: o alvo do `Info` vive no cabeçalho do
 *   painel, sempre perto do topo. Abrir embaixo é o certo por padrão.
 */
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

/** Formata o texto multi-linha no padrão do app (título / subtítulo / corpo). */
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

/**
 * API do app: `<Tooltip texto="..."><alvo/></Tooltip>`.
 *
 * `delayDuration` curto (150 ms) para não pesar a leitura. O
 * `skipDelayDuration` (que faz o segundo abrir na hora ao passar por uma
 * fileira) fica no PROVIDER — o Radix não aceita no Root.
 *
 * `asChild` no Trigger: o filho É o gatilho, sem `<span>` extra em volta — o
 * `span` que havia antes virava alvo de layout em barras flex e já causou
 * desalinhamento na titlebar.
 */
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
