// table.tsx — Table do shadcn, adaptado ao tema do app.
//
// POR QUE NÃO BASTA CONVERTER O <pre>
//   O PainelTrades desenha colunas com `padStart`/`padEnd` dentro de um <pre>.
//   Isso alinha porque a fonte é mono, mas não é tabela: leitor de tela lê um
//   bloco de texto corrido, não consegue ordenar, e cada pixel de ajuste de
//   coluna é conta de string no JS.
//
//   Com <table>, o alinhamento é do navegador, o cabeçalho é <th> (com `scope`),
//   o número alinha à direita por `tabular-nums`, e o responsivo vem de graça
//   com um wrapper que rola na horizontal.
import type { ComponentProps } from 'react';
import { cn } from '@/lib/utils';

function Table({ className, ...props }: ComponentProps<'table'>) {
  return (
    <div className="relative w-full overflow-auto">
      <table className={cn('w-full caption-bottom text-[11.5px]', className)} {...props} />
    </div>
  );
}

function TableHeader({ className, ...props }: ComponentProps<'thead'>) {
  return <thead className={cn('[&_tr]:border-b [&_tr]:border-panel-border', className)} {...props} />;
}

function TableBody({ className, ...props }: ComponentProps<'tbody'>) {
  return <tbody className={cn('[&_tr:last-child]:border-0', className)} {...props} />;
}

function TableRow({ className, ...props }: ComponentProps<'tr'>) {
  return (
    <tr
      className={cn(
        'border-b border-panel-border/40 transition-colors hover:bg-panel2/40',
        'data-[state=selected]:bg-panel2',
        className,
      )}
      {...props}
    />
  );
}

function TableHead({ className, ...props }: ComponentProps<'th'>) {
  return (
    <th
      scope="col"
      className={cn(
        'h-7 px-2 text-left align-middle font-mono text-[10px] font-semibold',
        'uppercase tracking-[.5px] text-panel-dim',
        className,
      )}
      {...props}
    />
  );
}

function TableCell({ className, ...props }: ComponentProps<'td'>) {
  return <td className={cn('px-2 py-1 align-middle', className)} {...props} />;
}

function TableCaption({ className, ...props }: ComponentProps<'caption'>) {
  return <caption className={cn('mt-2 text-[10.5px] text-panel-dim', className)} {...props} />;
}

export { Table, TableHeader, TableBody, TableRow, TableHead, TableCell, TableCaption };
