// PainelStack.partes — o desenho do painel: célula de peça e barra de ações.
//
// Vivem fora do PainelStack porque não têm estado: recebem tudo por props e só
// desenham. O painel cuida do IPC e do polling; aqui é apresentação pura.
import type { NomePeca, PecaEstado } from '../ipc/stack';

/** Bolinha de estado: verde com brilho = no ar, vermelha = fora. */
export function Cor({ noAr }: { noAr: boolean }) {
  return (
    <span
      aria-hidden
      className={`inline-block h-2 w-2 flex-none rounded-full ${
        noAr ? 'bg-ok shadow-[0_0_6px_var(--color-ok)]' : 'bg-bad/70'
      }`}
    />
  );
}

/**
 * Uma peça. Fora do ar, o botão inteiro vira a ação "subir" — é o alvo maior
 * possível, e não gasta um botão separado para cada peça.
 */
export function CelulaPeca({ nome, p, desabilitado, onSubir }: {
  nome: NomePeca;
  p: PecaEstado | undefined;
  desabilitado: boolean;
  onSubir: (n: NomePeca) => void;
}) {
  const noAr = !!p?.noAr;
  return (
    <button
      type="button"
      title={p?.dica}
      disabled={!p || desabilitado}
      onClick={() => (p && !noAr ? onSubir(nome) : undefined)}
      data-testid={`peca-${nome}`}
      data-no-ar={noAr ? '1' : '0'}
      className={`flex items-center gap-1.5 rounded-md border px-2 py-1.5 text-left text-[10.5px] transition-colors disabled:opacity-50 ${
        noAr
          ? 'border-panel-border bg-panel2 text-panel-dim'
          : 'border-bad/40 bg-bad/5 text-panel-txt hover:bg-bad/10'
      }`}
    >
      <Cor noAr={noAr} />
      <span className="min-w-0 flex-1 truncate">{p?.rotulo ?? nome}</span>
      {p && !noAr && <span className="font-mono text-[9px] opacity-70">subir</span>}
    </button>
  );
}

/** "Subir o que falta" + "derrubar" + a última mensagem. */
export function BarraAcoes({
  faltando, tudoOk, busy, msg, onSubirTudo, onDerrubar,
}: {
  faltando: number;
  tudoOk: boolean;
  busy: string | null;
  msg: { texto: string; ruim: boolean } | null;
  onSubirTudo: () => void;
  onDerrubar: () => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <button
        type="button"
        onClick={onSubirTudo}
        disabled={busy !== null || tudoOk}
        data-testid="stack-subir-tudo"
        className="rounded-md border border-ok/40 bg-ok/10 px-2.5 py-[3px] text-[10.5px] font-semibold uppercase tracking-[.4px] text-ok transition-colors hover:bg-ok/20 disabled:cursor-not-allowed disabled:opacity-40"
      >
        {busy === 'tudo' ? 'subindo…' : tudoOk ? 'tudo no ar' : `subir o que falta (${faltando})`}
      </button>
      <button
        type="button"
        onClick={onDerrubar}
        disabled={busy !== null || !tudoOk}
        data-testid="stack-derrubar"
        className="rounded-md border border-bad/40 px-2.5 py-[3px] text-[10.5px] font-semibold uppercase tracking-[.4px] text-bad transition-colors hover:bg-bad/10 disabled:cursor-not-allowed disabled:opacity-40"
      >
        derrubar
      </button>
      {msg && (
        <span
          data-testid="stack-msg"
          className={`ml-1 min-w-0 flex-1 truncate font-mono text-[10px] ${msg.ruim ? 'text-bad' : 'text-panel-dim'}`}
          title={msg.texto}
        >
          {msg.texto}
        </span>
      )}
    </div>
  );
}
