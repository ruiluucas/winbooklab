import { useState } from 'react';
import { Botao } from './Controles';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from './ui/dialog';

type Como = 'tudo' | 'app';

export interface ModalFecharProps {
  aberto: boolean;

  aoCancelar: () => void;

  aoFecharTudo: () => void;

  aoFecharSoApp: () => void;
}

/** Uma escolha só: o card decide o QUE desligar, o botão do rodapé decide SE
 *  desliga. Antes cada card tinha um botão gêmeo no rodapé ("Fechar tudo"
 *  aparecia duas vezes), o que pedia a mesma decisão duas vezes. */
export function ModalFechar({ aberto, aoCancelar, aoFecharTudo, aoFecharSoApp }: ModalFecharProps) {
  const [como, setComo] = useState<Como>('tudo');
  const [busy, setBusy] = useState<Como | null>(null);

  const fecha = () => {
    if (busy) return;
    setBusy(como);
    if (como === 'tudo') aoFecharTudo();
    else aoFecharSoApp();
  };

  const Card = ({ valor, titulo, texto }: { valor: Como; titulo: string; texto: string }) => {
    const ativo = como === valor;
    return (
      <label
        data-testid={`fechar-opcao-${valor}`}
        data-ativo={ativo ? 'sim' : 'nao'}
        className={`flex cursor-pointer items-start gap-2.5 rounded-md border p-3 transition-colors ${
          ativo ? 'border-accent/70 bg-panel2/60' : 'border-panel-border bg-panel2/20 hover:border-accent/40'
        }`}
      >
        <input
          type="radio"
          name="fechar-como"
          value={valor}
          className="mt-0.5 h-3.5 w-3.5 shrink-0 accent-[var(--color-accent)]"
          checked={ativo}
          onChange={() => setComo(valor)}
          disabled={busy !== null}
        />
        <span className="min-w-0">
          <span className="block font-medium text-panel-txt">{titulo}</span>
          <span className="block text-panel-dim">{texto}</span>
        </span>
      </label>
    );
  };

  return (
    <Dialog
      open={aberto}
      onOpenChange={(v) => { if (!v && !busy) aoCancelar(); }}
    >
      <DialogContent
        data-testid="modal-fechar"
        aria-describedby="fechar-desc"
        className="w-[min(520px,calc(100vw-32px))]"
      >
        <DialogHeader>
          <DialogTitle>Fechar o WinBookLab?</DialogTitle>
        </DialogHeader>

        <DialogDescription id="fechar-desc" className="!mt-2.5 !block px-[18px] text-sm text-panel-dim">
          O que você quer desligar junto?
        </DialogDescription>

        <div className="mt-3 flex flex-col gap-2 px-[18px] text-sm">
          <Card
            valor="tudo"
            titulo="Fechar tudo"
            texto={'Encerra o core, o banco, o andaime, o MetaTrader e a ponte. '
              + 'A máquina fica sem nenhum processo do projeto.'}
          />
          <Card
            valor="app"
            titulo="Só o app"
            texto={'Encerra só o core, o banco e o andaime. MetaTrader e ponte continuam '
              + 'de pé — a sessão da corretora não é perdida.'}
          />
        </div>

        <DialogFooter className="mt-3 gap-2">
          <Botao onClick={aoCancelar} disabled={busy !== null}>
            Cancelar
          </Botao>
          <Botao prim onClick={fecha} disabled={busy !== null}>
            {busy ? 'Fechando…' : como === 'tudo' ? 'Fechar tudo' : 'Fechar só o app'}
          </Botao>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
