import type { ReactNode } from 'react';

/** Uma linha de <select>. */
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
  return (
    <select
      id={id}
      value={valor}
      onChange={(e) => aoMudar(e.target.value)}
      className="w-full rounded-md border border-panel-border bg-bg px-[9px] py-1.5 font-mono text-[12px] text-panel-txt outline-none focus:border-accent"
    >
      {opcoes.map((o) => (
        <option key={o.valor} value={o.valor}>
          {o.rotulo}
        </option>
      ))}
    </select>
  );
}

/** Botão de ação (Cancelar/Salvar). `prim` = preenchido em azul. */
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
