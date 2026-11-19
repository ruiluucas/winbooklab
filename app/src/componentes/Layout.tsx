// Layout.tsx — a grade da tela.
//
// Cada painel pega do store SÓ o que pinta, no seu throttle. O Layout não
// segura dado ao vivo: se segurasse, um frame de 10 Hz re-renderizaria a grade
// e todos os filhos (o erro que o vanilla já pagou, CONTRATO-UI §2).
import { useMercado } from '../hooks/useMercado';
import { useConexao } from '../store/conexao';
import { useGrafico } from '../store/grafico';
import { PainelPreco } from './PainelPreco';
import { GrupoPainel, Painel as PainelRes, AlcaPainel } from './ui/resizable';
import { Bookmap } from './Bookmap';
import { LivroOfertas } from './LivroOfertas';
import { Metricas } from './Metricas';
import { PainelTrades } from './PainelTrades';
import { PainelLog } from './PainelLog';
import { PainelStack } from './PainelStack';
import { Info, Painel } from './Tooltip';
import type { Coluna } from './Bookmap.tipos';
import type { MercadoState } from '../store/mercado';
import type { ConfigApp } from './ModalConfig';
import type { Nivel } from './formato';

const DICA_BOOKMAP = 'Profundidade do book por preço ao longo do tempo. Cada coluna = um snapshot '
  + 'recebido pelo WS, sem query. Azul = bid, vermelho/quente = ask. Linha branca = mid. '
  + 'Scroll = zoom, arrastar = pan, duplo clique = enquadrar. Fuso BRT.';

const selLivro = (s: MercadoState) => ({
  ladder: (s.atual ? s.atual.ladder : []) as readonly Nivel[],
  mid: s.atual ? s.atual.mid : null,
});
const selBookmap = (s: MercadoState) => s.colunas;
const selMetricas = (s: MercadoState) => {
  const e = s.atual;
  return e ? {
    posicao: e.posicao, pernadas: e.pernadas, alvo: e.alvo, stop: e.stop, stats: e.stats,
  } : null;
};
const selTrades = (s: MercadoState) => {
  const e = s.atual;
  if (!e) return null;
  // `Trade` do contrato tem campos anuláveis; a tabela só desenha números que
  // existiram — entrada/saída/pnl nulos virariam "0" na tela (armadilha nº 3 do §7).
  return {
    trades: e.trades
      .filter((t) => t.entrada !== null && t.saida !== null && t.pnl !== null)
      .map((t) => ({
        entrada: t.entrada as number,
        saida: t.saida as number,
        pnl: t.pnl as number,
        motivo: t.motivo,
        dur: t.dur,
      })),
    n: e.stats.n,
    mediana: e.stats.mediana,
    sigma: e.sigma,
  };
};

export function Layout({ config }: { config: ConfigApp }) {
  const conectado = useConexao((s) => s.estado === 'conectado');
  const janelaMin = useGrafico((s) => s.janelaMin);
  const setJanela = useGrafico((s) => s.setJanela);
  const livro = useMercado('ladder', selLivro);
  const colunas = useMercado('bookmap', selBookmap);
  const metricas = useMercado('ladder', selMetricas);
  const trades = useMercado('ladder', selTrades);
  const log = useConexao((s) => s.log);

  // UMA coluna só. Antes era `xl:grid-cols-[minmax(0,1fr)_340px]`, mas o <main>
  // recebe UMA <section>: a segunda coluna de 340px ficava vazia e o conteúdo
  // parava ~390px antes da borda (medido: section=1099, main=1485). A coluna
  // lateral de book existe DENTRO da section, no grid de baixo.
  return (
    <main className="grid w-full flex-1 grid-cols-1 content-start gap-3.5 p-4">
      <section className="grid min-h-0 grid-cols-1 gap-3.5">
        {/* Ligar/derrubar a stack: fica no topo porque é a primeira coisa a
            fazer quando o app abre e diz "desconectado". */}
        <PainelStack />

        {/* PAINÉIS REDIMENSIONÁVEIS (react-resizable-panels).
            A divisão era fixa: `grid-cols-[minmax(0,1fr)_320px]`. Quem tem
            tela grande e quer o bookmap maior não tinha como. Agora arrasta.

            `defaultSize` em PORCENTAGEM (string sem unidade = %). Os 320px de
            antes viram ~20% numa janela de 1600; `minSize="14"` impede o livro
            de sumir. `autoSaveId` guarda a divisão no localStorage — o operador
            não reajusta a cada abertura. */}
        <GrupoPainel autoSave="wbl-preco-livro" className="min-h-0">
          <PainelRes defaultSize="78" minSize="45">
            <PainelPreco ativo={conectado} />
          </PainelRes>
          <AlcaPainel aria-label="Redimensionar preço e livro" />
          <PainelRes defaultSize="22" minSize="14" maxSize="45">
            <LivroOfertas ladder={livro.ladder} mid={livro.mid} />
          </PainelRes>
        </GrupoPainel>

        <Painel>
          <div className="mb-2.5 flex items-center gap-2">
            <h2 className="flex items-center text-[11px] font-semibold uppercase tracking-[.8px] text-panel-dim">
              Bookmap <Info texto={DICA_BOOKMAP} />
            </h2>
            <span className="ml-auto font-mono text-[10px] text-panel-dim" data-testid="bookmap-status">
              {colunas.length ? `${colunas.length} colunas` : '—'}
            </span>
          </div>
          <Bookmap
            colunas={colunas as Coluna[]}
            janelaMin={janelaMin}
            onJanelaChange={setJanela}
            cadenciaMs={config.bm}
            conectado={conectado}
          />
        </Painel>

        {metricas
          ? <Metricas posicao={metricas.posicao} pernadas={metricas.pernadas} alvo={metricas.alvo} stop={metricas.stop} stats={metricas.stats} />
          : <div className="rounded-[10px] border border-panel-border bg-panel p-3.5 text-[11px] text-panel-dim">aguardando o primeiro estado do core…</div>}

        <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
          {trades
            ? <PainelTrades trades={trades.trades} n={trades.n} mediana={trades.mediana} sigma={trades.sigma} />
            : <Painel><span className="text-[11px] text-panel-dim">— sem trades —</span></Painel>}
          <PainelLog linhas={log.map((l) => `${l.hora}  ${l.texto}`)} aoLimpar={() => useConexao.getState().limparLog()} />
        </div>
      </section>
    </main>
  );
}
