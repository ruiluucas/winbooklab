import { Campo } from './Campo';
import { Select } from './Controles';
import { Input } from './ui/input';
import { CAD_BOOKMAP, CAD_GRAFICO, DICA_WS, MEMORIAS, TIMEFRAMES, WS_VALIDO, type ConfigApp } from './config';

export interface CorpoConfigProps {
  rascunho: ConfigApp;
  /** "conectado"/"conectando"/"desconectado" — só para a linha de estado. */
  conexao: string;
  urlAtual: string;
  mudar: <K extends keyof ConfigApp>(k: K, v: ConfigApp[K]) => void;
  salvar: () => void;
  aviso: string | null;
}

const Secao = ({ children }: { children: string }) => (
  <div className="mb-1.5 mt-4 text-[10px] uppercase tracking-[.9px] text-panel-dim first:mt-0">{children}</div>
);

/** Campos do dialog, na ordem do index.html original. */
export function CorpoConfig({ rascunho, conexao, urlAtual, mudar, salvar, aviso }: CorpoConfigProps) {
  const ok = conexao === 'conectado';
  return (
    <div className="px-[18px] py-4">
      <Secao>Conexão</Secao>
      {/* `Input` do shadcn: a aparência do campo tem um dono só. Antes eram 6
          classes repetidas aqui; duas cópias divergem na terceira edição.
          `font-mono` fica porque é endereço de socket — o usuário confere
          caractere por caractere. */}
      <Campo rotulo="Endereço do WebSocket" dica="o core roda em container; esta porta vem mapeada" info={DICA_WS}>
        {(id) => (
          <Input
            id={id}
            value={rascunho.ws}
            spellCheck={false}
            autoComplete="off"
            placeholder="ws://127.0.0.1:8765"
            onChange={(e) => mudar('ws', e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && WS_VALIDO.test(rascunho.ws.trim())) salvar();
            }}
            className="font-mono"
          />
        )}
      </Campo>
      <div
        className={`mt-0.5 whitespace-pre-wrap rounded-[7px] border bg-[rgba(10,14,22,.45)] px-2.5 py-[7px] font-mono text-[10.5px] leading-normal ${
          ok ? 'border-[#1e4a34] text-ok' : 'border-[#4a2029] text-bad'
        }`}
        data-testid="cfg-ws-estado"
      >
        {ok ? `conectado · ${urlAtual}` : `desconectado · ${urlAtual}`}
      </div>

      <Secao>Atualização da interface</Secao>
      <Campo rotulo="Bookmap" dica="cadência de redesenho (o dado chega a 10×/s)">
        {(id) => <Select id={id} valor={String(rascunho.bm)} aoMudar={(v) => mudar('bm', Number(v))} opcoes={CAD_BOOKMAP} />}
      </Campo>
      <Campo rotulo="Book e painéis" dica="cadência do ladder e dos números">
        {(id) => (
          <Select id={id} valor={String(rascunho.paineis)} aoMudar={(v) => mudar('paineis', Number(v))} opcoes={CAD_BOOKMAP} />
        )}
      </Campo>
      <Campo rotulo="Gráfico" dica="cadência de atualização dos candles">
        {(id) => (
          <Select id={id} valor={String(rascunho.grafico)} aoMudar={(v) => mudar('grafico', Number(v))} opcoes={CAD_GRAFICO} />
        )}
      </Campo>

      <Secao>Padrões</Secao>
      <Campo rotulo="Timeframe inicial" dica="com que janela o gráfico abre">
        {(id) => <Select id={id} valor={rascunho.tf} aoMudar={(v) => mudar('tf', v)} opcoes={TIMEFRAMES} />}
      </Campo>
      <Campo rotulo="Memória do bookmap" dica="colunas guardadas (10×/s ≈ 3 min por 2000)">
        {(id) => <Select id={id} valor={String(rascunho.cols)} aoMudar={(v) => mudar('cols', Number(v))} opcoes={MEMORIAS} />}
      </Campo>

      {aviso && (
        <div role="alert" className="mt-3 rounded-[7px] border border-warn/30 bg-warn/10 px-[11px] py-[9px] text-[11px] leading-normal text-warn">
          {aviso}
        </div>
      )}
    </div>
  );
}
