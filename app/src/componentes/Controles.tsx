import type { ReactNode } from 'react';
import {
  SelectContent, SelectItem, SelectRoot, SelectTrigger, SelectValue,
} from './ui/select';

/** Uma linha de <select>. */
export interface Opcao {
  valor: string;
  rotulo: string;
}

/**
 * Select do app, motor Radix.
 *
 * A ASSINATURA NÃO MUDOU (`id`, `valor`, `aoMudar`, `opcoes`): os 6 usos do
 * `CorpoConfig` continuam iguais. O que mudou é quem desenha a lista.
 *
 * POR QUE NÃO O <select> NATIVO
 *   O nativo abre o menu do SISTEMA. No Electron/Linux é o popup do GTK: fonte,
 *   altura e cores do tema do ambiente, sem estilo possível. Num painel onde
 *   tudo é desenhado, parece outro programa. A lista também não é DOM da
 *   página, então teste nenhum conseguia ver as opções.
 */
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
      {/* `aria-label` no gatilho mantém o `getByLabelText` do teste antigo
          funcionando pelo <Label htmlFor>: o id vem de fora e o Radix aplica
          no botão, que é o controle real. */}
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
