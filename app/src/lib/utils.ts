// cn — junta classes condicionais e resolve conflito de Tailwind.
//
// POR QUE VALE TRAZER JUNTO COM O SHADCN
//   Sem `tailwind-merge`, `cn('px-2', props.className)` com `className="px-4"`
//   deixa as DUAS no DOM e quem ganha é a ordem no CSS — que o autor não
//   controla. Com merge, a última vence, e sobrescrever estilo de um componente
//   passa a ser previsível. É a peça que faz o resto do shadcn funcionar.
import { clsx, type ClassValue } from 'clsx';
import { twMerge } from 'tailwind-merge';

export function cn(...entradas: ClassValue[]): string {
  return twMerge(clsx(entradas));
}
