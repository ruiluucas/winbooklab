import { useId } from 'react';
import { ScrollArea } from './ui/scroll-area';
import { ScrollText } from 'lucide-react';

export interface PainelLogProps {
  /** Uma entrada por linha. O componente não guarda histórico: o store manda. */
  linhas: readonly string[];
  aoLimpar: () => void;
  maxAltura?: string;
}

const DICA =
  'Eventos do cliente: conexão, quedas, reconexões e comandos enviados.\nServe para saber se o problema é a rede ou o core.';

/** Diagnóstico: <pre> rolável + botão de limpar. Não parseia, só mostra. */
export function PainelLog({ linhas, aoLimpar, maxAltura = '300px' }: PainelLogProps) {
  const id = useId();
  const vazio = linhas.length === 0;

  return (
    <section
      className="panel min-w-0 rounded-[10px] border border-panel-border bg-panel p-3.5"
      data-testid="painel-log"
    >
      <div className="mb-2.5 flex items-center gap-2">
        <h2 className="flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-[.7px] text-panel-dim">
          {/* ScrollText: o painel é o log rolável do sistema. */}
          <ScrollText className="h-3 w-3 flex-none opacity-80" strokeWidth={2} aria-hidden />
          Diagnóstico
          <span
            className="ml-1 grid h-[13px] w-[13px] cursor-help place-items-center rounded-full border border-panel-border font-mono text-[9px] font-bold text-panel-dim"
            role="img"
            aria-label={DICA}
            title={DICA}
          >
            i
          </span>
        </h2>
        <button
          type="button"
          onClick={aoLimpar}
          disabled={vazio}
          title="Limpar o diagnóstico"
          aria-label="Limpar o diagnóstico"
          data-testid="btn-limpar-log"
          className="ml-auto grid h-[26px] place-items-center rounded-[7px] border border-panel-border bg-panel px-2.5 text-panel-dim transition-colors hover:bg-[#1d2537] hover:text-panel-txt disabled:cursor-not-allowed disabled:opacity-35"
        >
          <svg viewBox="0 0 16 16" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
            <path d="M13 8a5 5 0 1 1-1.5-3.6" />
            <path d="M13 2v3.5H9.5" />
          </svg>
        </button>
      </div>

      {/* ScrollArea do Radix no lugar de `overflow-auto`: a barra do Chromium
          dentro do painel escuro é trilho claro de 15 px, e ainda come largura
          do texto. A do Radix é uma div estilizada, não ocupa o conteúdo e não
          depende de pseudo-elemento de engine. `aria-live` fica no miolo para
          o leitor de tela anunciar linha nova. */}
      <ScrollArea
        className="min-h-[54px] rounded-[7px] border border-panel-border bg-bg"
        style={{ maxHeight: maxAltura }}
      >
        <pre
          id={id}
          role="log"
          aria-live="polite"
          aria-label="diagnóstico do cliente"
          className="whitespace-pre p-3 font-mono text-[10.5px] leading-[1.55] text-[#8b97ad]"
          data-testid="log-out"
        >
          {vazio ? '— sem saída —' : linhas.join('\n')}
        </pre>
      </ScrollArea>
    </section>
  );
}
