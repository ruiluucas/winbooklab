

import { useEffect, useState } from 'react';
import { Settings } from 'lucide-react';
import { BarraOperacao } from './BarraOperacao';
import { ModalFechar } from './ModalFechar';
import { BotaoJanela, Pilula, selPilulas } from './Titlebar.partes';
import { useMercado } from '../hooks/useMercado';
import { useConexao } from '../store/conexao';
import { janela } from '../ipc/janela';

export function Titlebar({ onConfig }: { onConfig: () => void }) {
  const estado = useConexao((s) => s.estado);
  const url = useConexao((s) => s.url);
  const [maximizada, setMaximizada] = useState(false);

  const [perguntaFechar, setPerguntaFechar] = useState(false);
  const dados = useMercado('status', selPilulas);
  const pedeFechar = () => setPerguntaFechar(true);

  useEffect(() => {
    let vivo = true;
    void janela.isMax().then((m) => { if (vivo) setMaximizada(m); });
    const off = janela.onState(setMaximizada);
    return () => { vivo = false; off(); };
  }, []);

  const ligado = estado === 'conectado';
  const conectando = estado === 'conectando';

  const sessao = dados.ponte && dados.ativo ? 'ligada' : dados.ponte ? 'ligando' : 'parada';
  const ponteRuim = ligado && !dados.ponte;
  const rotuloSessao = (sessao === 'ligada' ? 'sessão' : sessao) as string;

  return (
    <header className="titlebar arrasta sticky top-0 z-50 flex h-11 items-center gap-4 border-b border-panel-border bg-bg/90 pl-4 pr-2 backdrop-blur-md">
      <div className="flex min-w-0 items-center gap-2.5">
        <span className="h-2.5 w-2.5 flex-none rounded-full bg-accent shadow-[0_0_10px_var(--color-accent)]" />
        <span className="whitespace-nowrap text-[13px] font-semibold tracking-[-.1px]">Win Book Map</span>
        {}
      </div>

      <div className="nao-arrasta flex items-center gap-1.5">
        <Pilula
          k="ws"
          on={ligado || conectando}
          warn={conectando}
          rotulo={conectando ? 'conectando…' : ligado ? 'conectado' : 'desconectado'}
          texto={`Canal — ${conectando ? 'conectando' : ligado ? 'conectado' : 'desconectado'}\n${url}\nCore = coletor + estratégia em container; o app lê o anel em /dev/shm.`}
        />
        <Pilula
          k="sessao"
          on={sessao === 'ligada'}
          warn={sessao === 'ligando' || ponteRuim}
          rotulo={rotuloSessao}
          texto={`Sessão — ${sessao}\nPonte ${dados.ponte ? 'lendo o MT5' : 'sem leitura'} · regra ${dados.ativo ? 'autorizada' : 'parada'}\n"ligado" só com ponte E ativo.`}
        />
      </div>

      <div className="nao-arrasta ml-auto flex items-center gap-1">
        <BarraOperacao />
        <button
          type="button"
          aria-label="Configurações"
          title="Configurações — cadência da tela e timeframe padrão"
          onClick={onConfig}
          className="nao-arrasta grid h-8 w-8 place-items-center rounded-md text-panel-dim transition-colors hover:bg-panel2 hover:text-panel-txt"
        >
          {}
          <Settings className="h-3.5 w-3.5" strokeWidth={1.8} aria-hidden />
        </button>
        <span className="mx-1 h-5 w-px bg-panel-border" />
        <BotaoJanela icone="min" titulo="Minimizar" aoClicar={janela.min} />
        <BotaoJanela
          icone={maximizada ? 'rest' : 'max'}
          titulo={maximizada ? 'Restaurar' : 'Maximizar'}
          aoClicar={janela.max}
        />
        <BotaoJanela icone="fechar" titulo="Fechar" fechar aoClicar={pedeFechar} />
      </div>

      <ModalFechar
        aberto={perguntaFechar}
        aoCancelar={() => setPerguntaFechar(false)}
        aoFecharTudo={() => {
          // A limpeza roda no main e SÓ depois a janela fecha. Se o retorno não
          // vier (preload antigo), cai no fecharCom e o before-quit assume.
          const p = janela.fecharTudo?.();
          if (p && typeof (p as Promise<unknown>).catch === 'function') {
            (p as Promise<unknown>).catch(() => janela.fecharCom?.('tudo'));
          } else {
            janela.fecharCom?.('tudo');
          }
        }}
        aoFecharSoApp={() => janela.fecharCom?.('app')}
      />
    </header>
  );
}
