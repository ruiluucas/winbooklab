// PainelPreco.tsx — gráfico de candles a partir do mid que o core empurra.
//
// O React só reserva o <div>: quem desenha é o lightweight-charts, criado uma
// vez em `useChart`. A cadência é 500 ms (CONTRATO-UI §2) — a lib já faz o
// próprio update interno e um setState por mensagem é exatamente o que não fazer.
import { useEffect, useMemo } from 'react';
import { CandlestickChart } from 'lucide-react';
import { CabecalhoPainel, Info, Painel } from './Tooltip';
import { temVolumeDesenhavel } from './PainelPreco.partes';
import { useChart } from '../hooks/useChart';
import { useMercadoComVersao } from '../hooks/useMercado';
import { useGrafico, type Timeframe } from '../store/grafico';
import { useHistorico } from '../hooks/useHistorico';
import { enviar, registrarAck, useConexao } from '../store/conexao';
import { Tabs, TabsList, TabsTrigger } from './ui/tabs';

const TFS: readonly Timeframe[] = [
  { min: 10, bucket: 15, rotulo: '15s' },
  { min: 30, bucket: 60, rotulo: '1 min' },
  { min: 120, bucket: 300, rotulo: '5 min' },
];

const DICA = 'Candles montados no próprio app a partir do mid que o core empurra a cada 100 ms. '
  + 'Fuso em BRT. Barras embaixo = volume do candle.';

export function PainelPreco({ ativo }: { ativo: boolean }) {
  const chart = useChart();
  const bucket = useGrafico((s) => s.bucket);
  const trocar = useGrafico((s) => s.trocar);
  // Só troca de referência quando um candle novo aparece: o gráfico não precisa
  // do high/low do candle em andamento para decidir, e `update` é barato.
  // VERSÃO ALÉM DO VALOR (02/12/2026)
  //   `agregador.lista` em `store/analise.ts:73` é a MESMA referência entre
  //   atualizações (o agregador muta o candle corrente no lugar). O React
  //   comparava com `Object.is`, via a mesma referência e NÃO re-renderizava
  //   — o gráfico ficava parado enquanto o candle em andamento mudava.
  //   Aqui a versão entra nas dependências do efeito: ela muda a cada push,
  //   então `chart.aplicar` roda mesmo com o array idêntico. Nenhuma cópia
  //   do array é feita.
  const { valor: aoVivoBruto, versao: versaoGrafico } =
    useMercadoComVersao('grafico', (s) => s.analise?.candles ?? []);
  const aoVivo = aoVivoBruto as typeof aoVivoBruto;

  // O passado vem do banco pelo core; o ao vivo chega pelo push. Juntar os dois
  // é o que faz a tela abrir com 3 dias de histórico em vez de nascer vazia.
  const conectado = useConexao((s) => s.estado === 'conectado');
  const { candles: passado, estado: estadoHist, msg: msgHist } = useHistorico(
    enviar, registrarAck, conectado, ativo,
  );

  const candles = useMemo(() => {
    if (!passado.length) return aoVivo;
    // O CANDLE CORRENTE VEM DO AO VIVO, NÃO DO BANCO.
    // Antes era `c.time > ultimoHist`, que descarta justamente o candle em
    // andamento: o do banco termina no balde atual e o ao vivo também, então o
    // `>` nunca era verdade e o gráfico CONGELAVA no histórico — o sintoma de
    // "não atualiza em tempo real". Agora `>=`: o candle do balde corrente é
    // substituído pelo ao vivo, que é mais novo e tem o preço andando.
    const ultimoHist = passado[passado.length - 1].time;
    const novos = aoVivo.filter((c) => c.time >= ultimoHist);
    // O histórico vence até o ponto em que ele termina; do balde corrente em
    // diante quem manda é o push.
    const base = passado.filter((c) => c.time < ultimoHist);
    return [...base, ...novos];
  }, [passado, aoVivo]);

  useEffect(() => {
    if (ativo || candles.length) chart.aplicar(candles);
    // `versaoGrafico` é o sinal de "houve push novo": sem ela o efeito não
    // reexecuta quando só o conteúdo do array mudou. `candles` fica porque,
    // quando o histórico chega do banco, a referência realmente troca.
  }, [ativo, candles, chart, versaoGrafico]);

  const rotuloTf = useMemo(
    () => TFS.find((t) => t.bucket === bucket)?.rotulo ?? '1 min',
    [bucket],
  );

  // Há volume REAL no gráfico? Basta UM candle com `volume` numérico.
  //
  // DEFEITO (05/12/2026 — "fica mostrando vol: indisponível")
  //   Olhava `passado` (o histórico que vem do BANCO), não `candles` (a série
  //   que está desenhada). O banco devolve [t,o,h,l,c] sem volume, então
  //   `passado` era 100% `null` e a legenda dizia "indisponível" para SEMPRE —
  //   mesmo com o core mandando 297 buckets e o candle ao vivo valendo 27.
  //
  //   O histórico só poderia ter volume se o banco guardasse agressão; hoje
  //   não guarda. Quem tem o dado é o push ao vivo.
  const temVolume = temVolumeDesenhavel(candles);

  return (
    <Painel className="flex min-h-0 flex-col" data-testid="painel-preco">
      <CabecalhoPainel icone={CandlestickChart} titulo={
        <>Preço <span className="ml-1 font-mono normal-case tracking-normal text-accent">{rotuloTf}</span></>
      }>
        {/* Procedencia do dado: sem isto o operador nao sabe se o grafico abre
            com 3 dias de banco ou com a tela vazia do boot. */}
        <span
          data-testid="historico-status"
          title={msgHist}
          className={`font-mono text-[9.5px] ${
            estadoHist === 'ok' ? 'text-ok'
              : estadoHist === 'erro' ? 'text-bad'
                : estadoHist === 'carregando' ? 'text-accent' : 'text-panel-dim'
          }`}
        >
          {estadoHist === 'ok' ? `${passado.length} do banco`
            : estadoHist === 'carregando' ? 'lendo banco…'
              : estadoHist === 'erro' ? 'banco off'
                : estadoHist === 'vazio' ? 'sem histórico' : ''}
        </span>
        <Info texto={DICA} />
        {/* LEGENDA DO VOLUME (04/12/2026 — P0 da auditoria)
            O histograma inferior ERA amplitude de preço (|high-low|*10+1)
            rotulada como volume. Agora é contrato negociado de verdade,
            somado do `volPorSegundo`. A legenda diz qual dos dois está na
            tela — sem ela o operador não tem como saber se o dado é real. */}
        <span
          data-testid="volume-legenda"
          title={temVolume
            ? 'Contratos negociados no candle, somados da agressão (volPorSegundo)'
            : 'O core não está mandando volPorSegundo: o histograma fica vazio. '
              + 'Mostrar amplitude de preço ali seria informação enganosa.'}
          className={`font-mono text-[9.5px] ${temVolume ? 'text-panel-dim' : 'text-warn'}`}
        >
          {temVolume ? 'vol: contratos' : 'vol: indisponível'}
        </span>
        {/* Tabs do Radix no lugar da fileira de <button>. O visual é o mesmo;
            o que muda é o teclado: setas movem entre os timeframes, Home/End
            vão às pontas, e o leitor de tela anuncia "aba 2 de 3" em vez de
            "botão". Antes só o mouse trocava o gráfico. */}
        <Tabs value={String(bucket)} onValueChange={(v) => {
          const alvo = TFS.find((x) => String(x.bucket) === v);
          if (alvo) trocar(alvo);
        }}>
          <TabsList aria-label="Timeframe do gráfico">
            {TFS.map((t) => (
              <TabsTrigger key={t.bucket} value={String(t.bucket)}>
                {t.rotulo}
              </TabsTrigger>
            ))}
          </TabsList>
        </Tabs>
      </CabecalhoPainel>
      {/* Altura fixa por janela, não `flex-1`: o painel vive num grid de altura
          indefinida e `flex-1` faz a altura depender do conteúdo — que é o
          mesmo gráfico. Ver o comentário do Bookmap sobre a realimentação. */}
      <div ref={chart.ref} className="h-[clamp(240px,42vh,460px)] w-full" data-testid="grafico" />
    </Painel>
  );
}
