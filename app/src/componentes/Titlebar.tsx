// Titlebar.tsx — barra superior: identidade, pílulas de estado e janela.
//
// Cadência: a titlebar é "status" (1000 ms). Ela é a primeira coisa que o
// operador olha e a última que precisa de 10 Hz — reprocessar pílula por
// mensagem foi uma das causas do travamento na versão vanilla.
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
  // Card de fechamento (07/12/2026 — pedido do dono): o "X" deixou de fechar
  // direto e passou a perguntar o que desligar junto.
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
  // DUAS COISAS DIFERENTES: `conexao` = app fala com o core; `ponte` = o core
  // fala com o MT5. Mostrar "desconectado" com o core no ar esconde o culpado.
  const sessao = dados.ponte && dados.ativo ? 'ligada' : dados.ponte ? 'ligando' : 'parada';
  const ponteRuim = ligado && !dados.ponte;
  const rotuloSessao = (sessao === 'ligada' ? 'sessão' : sessao) as string;

  return (
    <header className="titlebar arrasta sticky top-0 z-50 flex h-11 items-center gap-4 border-b border-panel-border bg-bg/90 pl-4 pr-2 backdrop-blur-md">
      <div className="flex min-w-0 items-center gap-2.5">
        <span className="h-2.5 w-2.5 flex-none rounded-full bg-accent shadow-[0_0_10px_var(--color-accent)]" />
        <span className="whitespace-nowrap text-[13px] font-semibold tracking-[-.1px]">Win Book Map</span>
        {/* A URL DO WS SAIU DAQUI. Era `ws://127.0.0.1:8765` em texto cru na
            barra: ocupa espaço, muda de tamanho em toda porta efêmera e ninguém
            lê. O lugar dela é o dialog de configurações (campo editável) e o
            tooltip da pílula "ws", que continuam mostrando. */}
      </div>

      <div className="nao-arrasta flex items-center gap-1.5">
        <Pilula
          k="ws"
          on={ligado || conectando}
          warn={conectando}
          rotulo={conectando ? 'conectando…' : ligado ? 'conectado' : 'desconectado'}
          texto={`WebSocket — ${conectando ? 'conectando' : ligado ? 'conectado' : 'desconectado'}\n${url}\nCore = coletor + estratégia em container; o app só consome o push.`}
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
          title="Configurações — endereço do WebSocket, cadência da tela e timeframe padrão"
          onClick={onConfig}
          className="nao-arrasta grid h-8 w-8 place-items-center rounded-md text-panel-dim transition-colors hover:bg-panel2 hover:text-panel-txt"
        >
          {/* Ícone do lucide (04/12/2026). Era um `<svg viewBox="0 0 16 16">`
              com uma engrenagem desenhada à mão em 8 traços de coordenada
              fixa: não escalava, mudava de espessura a cada edição e nenhum
              outro botão do app o seguia. */}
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
        aoFecharTudo={() => janela.fecharCom?.('tudo')}
        aoFecharSoApp={() => janela.fecharCom?.('app')}
      />
    </header>
  );
}
