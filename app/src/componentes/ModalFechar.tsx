import { useState } from 'react';
import { Botao } from './Controles';
import {
  Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle,
} from './ui/dialog';

export interface ModalFecharProps {
  aberto: boolean;
  /** Cancelou: não fecha nada. */
  aoCancelar: () => void;
  /** Confirmou "fechar tudo": derruba containers, MT5 e ponte, e encerra o app. */
  aoFecharTudo: () => void;
  /** Confirmou "só o app": derruba containers, mas deixa o MT5 de pé. */
  aoFecharSoApp: () => void;
}

/**
 * Card de confirmação do botão "Fechar" da titlebar (07/12/2026).
 *
 * O PEDIDO
 *   "quando eu clicar em Fechar, gostaria que aparecesse um card na tela
 *    perguntando se eu gostaria de fechar e com isso fechar todos os
 *    containers e metatrader junto"
 *
 * POR QUE DUAS OPÇÕES E NÃO UMA
 *   Antes de 04/12 fechar o app matava o MT5 junto, e o dono pediu o
 *   contrário: o terminal podia sobreviver (é ele que segura a sessão da
 *   corretora; reabrir custa login, e em 07/12 sete reinícios custaram tempo
 *   de captura). Agora ele pediu o oposto — fechar tudo.
 *
 *   Os dois pedidos são legítimos e dependem do momento: fechar para ir
 *   embora (quer tudo desligado) ou fechar para reabrir o app em seguida
 *   (não quer religar o MT5). Um card com UMA opção forçaria a escolha
 *   errada metade das vezes, então o card oferece as duas — com a padrão
 *   (fechar tudo) em destaque, que é o que ele pediu hoje.
 *
 *   Não existe "fechar sem parar nada": isso deixaria core e banco rodando
 *   sem app, que é o estado que o `fecharApp` já evitava desde 04/12.
 */
export function ModalFechar({ aberto, aoCancelar, aoFecharTudo, aoFecharSoApp }: ModalFecharProps) {
  const [busy, setBusy] = useState<'tudo' | 'app' | null>(null);

  // O confirma abre a stack de parada, que leva segundos (compose stop, join
  // de threads, wineserver -k). Travar os botões evita o duplo clique, que
  // dispararia duas ordens de parada concorrentes — o mesmo tipo de corrida
  // que matou a ponte em 07/12.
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
