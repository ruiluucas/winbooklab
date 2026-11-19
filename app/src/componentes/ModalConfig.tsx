import { useCallback, useEffect, useId, useState } from 'react';
import { Tooltip } from './Tooltip';
import { Botao } from './Controles';
import { FundoModal, useEsc } from './Dialogo';
import { CorpoConfig } from './CorpoConfig';
import { WS_VALIDO, type ConfigApp } from './config';

export { CONFIG_PADRAO, type ConfigApp } from './config';

export interface ModalConfigProps {
  aberto: boolean;
  config: ConfigApp;
  /** "conectado"/"conectando"/"desconectado" — só para a linha de estado. */
  conexao: string;
  urlAtual: string;
  aoFechar: () => void;
  aoSalvar: (c: ConfigApp) => void;
}

/**
 * Dialog de configurações. Valida o endereço aqui; reconectar, redimensionar o
 * buffer do bookmap e trocar o timeframe é do pai (aoSalvar).
 */
export function ModalConfig({ aberto, config, conexao, urlAtual, aoFechar, aoSalvar }: ModalConfigProps) {
  const idTit = useId();
  const [rascunho, setRascunho] = useState<ConfigApp>(config);
  const [aviso, setAviso] = useState<string | null>(null);
  const ref = useEsc(aberto, aoFechar);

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

  if (!aberto) return null;

  return (
    <FundoModal onFechar={aoFechar}>
      <div
        ref={ref}
        role="dialog"
        aria-modal="true"
        aria-labelledby={idTit}
        className="max-h-[calc(100vh-80px)] w-[min(560px,100%)] overflow-auto rounded-xl border border-panel-border bg-panel shadow-[0_24px_70px_rgba(0,0,0,.65)]"
        data-testid="modal-config"
      >
        <div className="sticky top-0 flex items-center justify-between rounded-t-xl border-b border-panel-border bg-panel px-[18px] py-3.5">
          <h3 id={idTit} className="text-[13px] font-semibold uppercase tracking-[.7px]">
            Configurações
          </h3>
          <Tooltip texto="Fechar (Esc)">
            <button
              type="button"
              onClick={aoFechar}
              aria-label="Fechar"
              className="grid h-[30px] w-[34px] place-items-center rounded-[7px] border border-panel-border bg-panel text-panel-dim hover:text-panel-txt"
            >
              <svg viewBox="0 0 12 12" className="h-3.5 w-3.5" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round">
                <path d="M3 3l6 6M9 3l-6 6" />
              </svg>
            </button>
          </Tooltip>
        </div>

        <CorpoConfig
          rascunho={rascunho}
          conexao={conexao}
          urlAtual={urlAtual}
          mudar={mudar}
          salvar={salvar}
          aviso={aviso}
        />

        <div className="sticky bottom-0 flex justify-end gap-2 rounded-b-xl border-t border-panel-border bg-panel px-[18px] py-3.5">
          <Botao onClick={aoFechar}>Cancelar</Botao>
          <Botao prim onClick={salvar}>
            Salvar
          </Botao>
        </div>
      </div>
    </FundoModal>
  );
}
