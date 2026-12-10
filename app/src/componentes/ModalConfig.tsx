import { useCallback, useEffect, useState } from 'react';
import { Tooltip } from './Tooltip';
import { Botao } from './Controles';
import { CorpoConfig } from './CorpoConfig';
import { WS_VALIDO, type ConfigApp } from './config';
import {
  Dialog, DialogClose, DialogContent, DialogFooter, DialogHeader, DialogTitle,
} from './ui/dialog';

export { CONFIG_PADRAO, type ConfigApp } from './config';

export interface ModalConfigProps {
  aberto: boolean;
  config: ConfigApp;

  conexao: string;
  urlAtual: string;
  aoFechar: () => void;
  aoSalvar: (c: ConfigApp) => void;
}

export function ModalConfig({ aberto, config, conexao, urlAtual, aoFechar, aoSalvar }: ModalConfigProps) {
  const [rascunho, setRascunho] = useState<ConfigApp>(config);
  const [aviso, setAviso] = useState<string | null>(null);

  useEffect(() => {
    if (!aberto) return;
    setRascunho(config);
    setAviso(null);
  }, [aberto, config]);

  const salvar = useCallback(() => {
    const ws = rascunho.ws.trim();
    if (!WS_VALIDO.test(ws)) {
      setAviso('Endereço inválido. Use ws://host:porta (ou wss://).');
      return;
    }
    aoSalvar({ ...rascunho, ws });
  }, [rascunho, aoSalvar]);

  const mudar = <K extends keyof ConfigApp>(k: K, v: ConfigApp[K]) =>
    setRascunho((r) => ({ ...r, [k]: v }));

  return (
    <Dialog open={aberto} onOpenChange={(v) => { if (!v) aoFechar(); }}>
      <DialogContent data-testid="modal-config" aria-describedby={undefined}>
        <DialogHeader>
          <DialogTitle>Configurações</DialogTitle>
          <Tooltip texto="Fechar (Esc)">
            <DialogClose
              aria-label="Fechar"
              className="grid h-[30px] w-[34px] place-items-center rounded-[7px] border border-panel-border bg-panel text-panel-dim hover:text-panel-txt"
            >
              <svg viewBox="0 0 12 12" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
                <path d="M3 3l6 6M9 3l-6 6" />
              </svg>
            </DialogClose>
          </Tooltip>
        </DialogHeader>

        <CorpoConfig
          rascunho={rascunho}
          conexao={conexao}
          urlAtual={urlAtual}
          mudar={mudar}
          salvar={salvar}
          aviso={aviso}
        />

        <DialogFooter>
          <Botao onClick={aoFechar}>Cancelar</Botao>
          <Botao prim onClick={salvar}>
            Salvar
          </Botao>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
