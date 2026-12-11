

import { useCallback, useEffect, useRef, useState } from 'react';
import { useMercado, useMercadoComVersao } from '../hooks/useMercado';
import { GrupoPainel, Painel as PainelRes, AlcaPainel } from './ui/resizable';
import { useConexao } from '../store/conexao';
import { useGrafico } from '../store/grafico';
import { Bookmap } from './Bookmap';
import { LivroOfertas } from './LivroOfertas';
import { Metricas } from './Metricas';
import { PainelTrades } from './PainelTrades';
import { PainelLog } from './PainelLog';
import { PainelStack } from './PainelStack';
import { PainelMicroestrutura } from './PainelMicroestrutura';
import { PainelCaptura } from './PainelCaptura';
import { CamadaVP } from './CamadaVP';
import { Info, Painel } from './Tooltip';
import type { Coluna } from './Bookmap.tipos';
import type { MercadoState } from '../store/mercado';
import type { ConfigApp } from './ModalConfig';
import type { Nivel } from './formato';
import { LayoutGrid } from 'lucide-react';
import { Loader } from 'lucide-react';
import { Receipt } from 'lucide-react';
import { EstadoVazio } from './EstadoVazio';

const DICA_BOOKMAP = 'Profundidade do book por preço ao longo do tempo. Cada coluna = um snapshot '
  + 'recebido pelo canal /dev/shm, sem query. Azul = bid, vermelho/quente = ask. Linha branca = mid. '
  + 'Scroll = zoom, arrastar = pan, duplo clique = enquadrar. Fuso BRT.';

const selLivro = (s: MercadoState) => ({
  ladder: (s.atual ? s.atual.ladder : []) as readonly Nivel[],
  mid: s.atual ? s.atual.mid : null,
});
const selBookmap = (s: MercadoState) => s.colunas;
const selMicro = (s: MercadoState) => s.atual?.microestrutura ?? null;
const selMetricas = (s: MercadoState) => {
  const e = s.atual;
  return e ? {
    posicao: e.posicao, pernadas: e.pernadas, alvo: e.alvo, stop: e.stop, stats: e.stats,
  } : null;
};
const selTrades = (s: MercadoState) => {
  const e = s.atual;
  if (!e) return null;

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

  const { valor: colunas, versao: versaoBookmap } =
    useMercadoComVersao('bookmap', selBookmap as (s: MercadoState) => Coluna[]);
  const metricas = useMercado('ladder', selMetricas);
  const trades = useMercado('ladder', selTrades);
  const log = useConexao((s) => s.log);

  const micro = useMercado('status', selMicro);
  const [faixaPreco, setFaixaPreco] = useState<{ pMin: number; pMax: number; altura: number } | null>(null);
  const [larguraBookmap, setLarguraBookmap] = useState(0);
  const caixaBookmap = useRef<HTMLDivElement | null>(null);

  const aoMudarFaixa = useCallback((f: { pMin: number; pMax: number }) => {
    const h = caixaBookmap.current?.clientHeight ?? 0;
    setFaixaPreco((atual) =>
      atual && atual.pMin === f.pMin && atual.pMax === f.pMax && atual.altura === h
        ? atual
        : { pMin: f.pMin, pMax: f.pMax, altura: h });
  }, []);

  useEffect(() => {
    const el = caixaBookmap.current;
    if (!el) return;
    const ro = new ResizeObserver(([e]) => {
      setLarguraBookmap(e.contentRect.width);
      const h = e.contentRect.height;
      setFaixaPreco((atual) => (atual && atual.altura === h ? atual : atual ? { ...atual, altura: h } : null));
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  return (
    <main className="grid w-full flex-1 grid-cols-1 content-start gap-3.5 p-4">
      <section className="grid min-h-0 grid-cols-1 gap-3.5">
        {}
        <PainelStack />

        {}
        <div className="rounded-[10px] border border-panel-border bg-panel">
          <PainelCaptura />
        </div>

        {}
        <div className="rounded-[10px] border border-panel-border bg-panel">
          <PainelMicroestrutura />
        </div>

        {}
        <GrupoPainel autoSave="wbl-livro-bookmap" className="min-h-0">
          <PainelRes defaultSize="74" minSize="45">
            <Painel>
              <div className="mb-2.5 flex items-center gap-2">
                <h2 className="flex items-center gap-1.5 text-[12px] font-semibold uppercase tracking-[.7px] text-panel-dim">
                  {}
                  <LayoutGrid className="h-3 w-3 flex-none opacity-80" strokeWidth={2} aria-hidden />
                  Bookmap <Info texto={DICA_BOOKMAP} />
                </h2>
                <span className="ml-auto font-mono text-[10px] text-panel-dim" data-testid="bookmap-status">
                  {colunas.length ? `${colunas.length} colunas` : '—'}
                </span>
              </div>
              <div className="relative" ref={caixaBookmap}>
                <Bookmap
                  colunas={colunas as Coluna[]}
                  versao={versaoBookmap}
                  janelaMin={janelaMin}
                  onJanelaChange={setJanela}
                  cadenciaMs={config.bm}
                  conectado={conectado}
                  onFaixa={aoMudarFaixa}
                />
                {}
                {faixaPreco && (
                  <CamadaVP
                    micro={micro}
                    faixa={{ pMin: faixaPreco.pMin, pMax: faixaPreco.pMax, altura: faixaPreco.altura }}
                    largura={larguraBookmap}
                  />
                )}
              </div>
            </Painel>
          </PainelRes>
          <AlcaPainel aria-label="Redimensionar bookmap e livro" />
          <PainelRes defaultSize="26" minSize="14" maxSize="45">
            <div className="h-full rounded-[10px] border border-panel-border bg-panel">
              <LivroOfertas ladder={livro.ladder} mid={livro.mid} />
            </div>
          </PainelRes>
        </GrupoPainel>

        {metricas
          ? <Metricas posicao={metricas.posicao} pernadas={metricas.pernadas} alvo={metricas.alvo} stop={metricas.stop} stats={metricas.stats} />
          : <EstadoVazio
              icone={Loader}
              titulo="aguardando o core"
              texto="o painel preenche no primeiro estado que chegar pelo canal"
              tom="neutro"
            />}

        <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
          {trades
            ? <PainelTrades trades={trades.trades} n={trades.n} mediana={trades.mediana} sigma={trades.sigma} />
            : <Painel>
                <EstadoVazio
                  icone={Receipt}
                  titulo="nenhum trade ainda"
                  texto="as operações aparecem aqui quando a regra autorizar uma entrada"
                  tom="ok"
                />
              </Painel>}
          <PainelLog linhas={log.map((l) => `${l.hora}  ${l.texto}`)} aoLimpar={() => useConexao.getState().limparLog()} />
        </div>
      </section>
    </main>
  );
}
