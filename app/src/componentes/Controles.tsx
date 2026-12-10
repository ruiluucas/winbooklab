import type { ReactNode } from 'react';
import {
  SelectContent, SelectItem, SelectRoot, SelectTrigger, SelectValue,
} from './ui/select';

export interface Opcao {
  valor: string;
  rotulo: string;
}

export function Select({
  id,
  valor,
  aoMudar,
  opcoes,
}: {
  id?: string;
  valor: string;
  aoMudar: (v: string) => void;
  opcoes: readonly Opcao[];
}) {
  const atual = opcoes.find((o) => o.valor === valor);
  return (
    <SelectRoot value={valor} onValueChange={aoMudar}>
      {}
      <SelectTrigger id={id} aria-label={atual?.rotulo}>
        <SelectValue placeholder="—" />
      </SelectTrigger>
      <SelectContent>
        {opcoes.map((o) => (
          <SelectItem key={o.valor} value={o.valor}>
            {o.rotulo}
          </SelectItem>
        ))}
      </SelectContent>
    </SelectRoot>
  );
}

export function Botao({
  children,
  prim = false,
  ...rest
}: { children: ReactNode; prim?: boolean } & React.ButtonHTMLAttributes<HTMLButtonElement>) {
  return (
    <button
      type="button"
      className={`rounded-[7px] border px-4 py-2 text-[12px] transition-colors disabled:opacity-40 ${
        prim
          ? 'border-accent bg-accent text-white hover:bg-[#3d7bf0]'
          : 'border-panel-border bg-panel2 text-panel-txt hover:bg-[#1d2537]'
      }`}
      {...rest}
    >
      {children}
    </button>
  );
}
