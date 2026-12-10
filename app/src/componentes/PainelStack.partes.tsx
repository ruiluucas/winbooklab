

import type { NomePeca, PecaEstado } from '../ipc/stack';

export function mensagemDaSubida(
  passos: readonly { peca: string; ok: boolean }[],
  ok: boolean,
): { texto: string; ruim: boolean } | null {
  const falharam = passos.filter((p) => !p.ok).map((p) => p.peca);
  if (ok && falharam.length === 0) return null;
  if (falharam.length === 0) {

    return { texto: 'a subida falhou — veja o diagnóstico', ruim: true };
  }
  return {
    texto: `falhou: ${falharam.join(', ')}`,
    ruim: true,
  };
}

export function Cor({ noAr, degradada }: { noAr: boolean; degradada?: boolean }) {
  const cor = !noAr
    ? 'bg-bad/70'
    : degradada
      ? 'bg-warn shadow-[0_0_5px_var(--color-warn)]'
      : 'bg-ok shadow-[0_0_5px_var(--color-ok)]';
  return <span aria-hidden className={`inline-block h-1.5 w-1.5 flex-none rounded-full ${cor}`} />;
}

export function CelulaPeca({ nome, p, desabilitado, onSubir }: {
  nome: NomePeca;
  p: PecaEstado | undefined;
  desabilitado: boolean;
  onSubir: (n: NomePeca) => void;
}) {
  const noAr = !!p?.noAr;
  const degradada = !!p?.degradada;
  const fora = !noAr;

  const classe = fora
    ? 'border-bad/45 bg-bad/10 text-bad hover:bg-bad/20'
    : degradada
      ? 'border-warn/45 bg-warn/10 text-warn hover:bg-warn/20'
      : 'border-panel-border bg-panel2 text-panel-dim';

  return (
    <button
      type="button"
      title={p?.detalhe ? `${p.dica}\n\n${p.detalhe}` : p?.dica}
      disabled={!p || desabilitado}
      onClick={() => (p && !noAr ? onSubir(nome) : undefined)}
      data-testid={`peca-${nome}`}
      data-no-ar={noAr ? '1' : '0'}
      data-degradada={degradada ? '1' : '0'}
      className={`flex items-center gap-1 rounded-full border px-1.5 py-[1px] text-[9.5px] transition-colors disabled:opacity-50 ${classe}`}
    >
      <Cor noAr={noAr} degradada={degradada} />
      <span className="whitespace-nowrap">{nome === 'ponte' ? 'ponte' : nome}</span>
      {fora && <span className="font-mono text-[8px] opacity-80">↑</span>}
    </button>
  );
}

export function BarraAcoes({
  faltando, tudoOk, busy, msg, onSubirTudo, onDerrubar, onAbrirApp,
}: {
  faltando: number;
  tudoOk: boolean;
  busy: string | null;
  msg: { texto: string; ruim: boolean } | null;
  onSubirTudo: () => void;
  onDerrubar: () => void;

  onAbrirApp?: () => void;
}) {
  return (
    <div className="flex min-w-0 items-center gap-1">
      <button
        type="button"
        onClick={onSubirTudo}
        disabled={busy !== null || tudoOk}
        data-testid="stack-subir-tudo"
        className="whitespace-nowrap rounded-full border border-ok/40 bg-ok/10 px-1.5 py-[1px] text-[9.5px] font-semibold text-ok transition-colors hover:bg-ok/20 disabled:cursor-not-allowed disabled:opacity-35"
      >
        {busy === 'tudo' ? 'subindo…' : tudoOk ? 'no ar' : `subir (${faltando})`}
      </button>
      {onAbrirApp && (
        <button
          type="button"
          onClick={onAbrirApp}
          disabled={busy !== null}
          data-testid="stack-abrir-app"
          title="Abre a janela do app (esta tela é o renderer em dev)"
          className="whitespace-nowrap rounded-full border border-accent/40 px-1.5 py-[1px] text-[9.5px] font-semibold text-accent transition-colors hover:bg-accent/10 disabled:opacity-35"
        >
          app
        </button>
      )}
      <button
        type="button"
        onClick={onDerrubar}
        disabled={busy !== null || !tudoOk}
        data-testid="stack-derrubar"
        className="whitespace-nowrap rounded-full border border-bad/40 px-1.5 py-[1px] text-[9.5px] font-semibold text-bad transition-colors hover:bg-bad/10 disabled:cursor-not-allowed disabled:opacity-35"
      >
        derrubar
      </button>
      {msg && (
        <span
          data-testid="stack-msg"
          className={`min-w-0 max-w-[240px] truncate font-mono text-[9px] ${msg.ruim ? 'text-bad' : 'text-panel-dim'}`}
          title={msg.texto}
        >
          {msg.texto}
        </span>
      )}
    </div>
  );
}
