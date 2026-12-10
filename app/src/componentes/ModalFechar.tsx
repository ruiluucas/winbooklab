import { useState } from 'react';
import { Botao } from './Controles';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from './ui/dialog';

export interface ModalFecharProps {
  aberto: boolean;

  aoCancelar: () => void;

  aoFecharTudo: () => void;

  aoFecharSoApp: () => void;
}

export function ModalFechar({ aberto, aoCancelar, aoFecharTudo, aoFecharSoApp }: ModalFecharProps) {
  const [busy, setBusy] = useState<'tudo' | 'app' | null>(null);

  const fecha = (qual: 'tudo' | 'app') => {
    if (busy) return;
    setBusy(qual);
    if (qual === 'tudo') aoFecharTudo();
    else aoFecharSoApp();
  };

  return (
    <Dialog
      open={aberto}
      onOpenChange={(v) => { if (!v && !busy) aoCancelar(); }}
    >
      <DialogContent data-testid="modal-fechar" aria-describedby="fechar-desc">
        <DialogHeader>
          <DialogTitle>Fechar o WinBookLab?</DialogTitle>
        </DialogHeader>

        <DialogDescription id="fechar-desc" className="text-sm text-panel-dim">
          O que você quer desligar junto?
        </DialogDescription>

        <div className="mt-1 flex flex-col gap-2 text-sm">
          <div className="rounded-md border border-panel-border bg-panel2/40 p-3">
            <div className="font-medium text-panel-txt">Fechar tudo</div>
            <div className="text-panel-dim">
              Para o core, o banco e o andaime, encerra o MetaTrader e a ponte.
              A máquina fica sem nenhum processo do projeto.
            </div>
          </div>
          <div className="rounded-md border border-panel-border bg-panel2/20 p-3">
            <div className="font-medium text-panel-txt">Só o app</div>
            <div className="text-panel-dim">
              Para o core, o banco e o andaime. O MetaTrader e a ponte
              continuam de pé — a sessão da corretora não é perdida.
            </div>
          </div>
        </div>

        <DialogFooter className="mt-2 gap-2">
          <Botao onClick={aoCancelar} disabled={busy !== null}>
            Cancelar
          </Botao>
          <Botao onClick={() => fecha('app')} disabled={busy !== null}>
            {busy === 'app' ? 'Fechando…' : 'Só o app'}
          </Botao>
          <Botao prim onClick={() => fecha('tudo')} disabled={busy !== null}>
            {busy === 'tudo' ? 'Fechando…' : 'Fechar tudo'}
          </Botao>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
