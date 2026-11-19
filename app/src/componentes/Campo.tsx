import { useId, type ReactNode } from 'react';
import { Info } from './Tooltip';
import { TemplateModal } from './TemplateModal';

/** Um campo do modal: rótulo + dica em cima, controle de largura cheia embaixo. */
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
      <div className="flex items-center text-[12px] text-panel-txt">
        {/* label sozinho: getByLabelText casa o texto exato, sem o "i" do Info */}
        <label htmlFor={id}>{rotulo}</label>
        {info && <Info texto={info} className="ml-1" />}
      </div>
      {dica && <div className="mt-0.5 font-mono text-[10px] text-panel-dim">{dica}</div>}
      <TemplateModal>{children(id)}</TemplateModal>
    </div>
  );
}
