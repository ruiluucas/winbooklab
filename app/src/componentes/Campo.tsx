import { useId, type ReactNode } from 'react';
import { Info } from './Tooltip';
import { TemplateModal } from './TemplateModal';
import { Label } from './ui/input';

/**
 * Um campo do modal: rótulo + dica em cima, controle de largura cheia embaixo.
 *
 * O `<label htmlFor>` virou `Label` do Radix: ele associa ao controle mesmo com
 * id gerado por `useId` e trata o clique para focar o alvo — inclusive quando o
 * alvo é um componente que não é `<input>` nativo (o `Select` do Radix). Com
 * `<label>` cru, clicar no texto de um Select do Radix não abria a lista.
 */
export function Campo({
  rotulo,
  dica,
  info,
  children,
}: {
  rotulo: string;
  dica?: string;
  info?: string;
  children: (id: string) => ReactNode;
}) {
  const id = useId();
  return (
    <div className="border-b border-panel-border/55 py-2 last:border-b-0">
      <div className="flex items-center">
        {/* label sozinho: getByLabelText casa o texto exato, sem o "i" do Info */}
        <Label htmlFor={id}>{rotulo}</Label>
        {info && <Info texto={info} className="ml-1" />}
      </div>
      {dica && <div className="mt-0.5 font-mono text-[10px] text-panel-dim">{dica}</div>}
      <TemplateModal>{children(id)}</TemplateModal>
    </div>
  );
}
