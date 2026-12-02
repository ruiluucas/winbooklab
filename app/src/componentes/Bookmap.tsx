// Bookmap — heatmap de profundidade em <canvas>; React so reserva o elemento.
//
// X = tempo (uma coluna por snapshot), Y = preco, cor = volume parado.
// O React so monta o <canvas> e guarda o dado em ref; zoom, pan e hover ficam em
// `useBookmap` e o desenho em `useCanvas` (rAF + throttle). Nada re-renderiza no
// desenho, e nao ha <div> por celula (~2000 nos a 300 ms travaria).
// Gestos: scroll = zoom, arrastar = pan, duplo clique = enquadrar.
import { useEffect, useRef } from 'react';
import { useBookmap } from '../hooks/useBookmap';
import { useCanvas } from '../hooks/useCanvas';
import { desenharBookmap } from './Bookmap.desenho';
import { colunasDaJanela, faixaSimples, janela } from './Bookmap.geometria';
import type { Coluna, Status } from './Bookmap.tipos';

export type { Coluna, Status } from './Bookmap.tipos';

export interface BookmapProps {
  colunas: Coluna[];
  /**
   * Contador de atualizações vindas do store.
   *
   * `colunas` é mutado no lugar (mesma referência entre pushes), então o
   * React não re-renderiza por mudança de prop. A versão muda a cada push
   * e é o que dispara a repintura do canvas — sem copiar o array.
   */
  versao?: number;
  janelaMin: number;
  cadenciaMs?: number;
  conectado?: boolean;
  onStatus?: (s: Status) => void;
  onJanelaChange?: (m: number) => void;
  className?: string;
  /**
   * Altura do canvas. Opcional porque o padrão serve o layout ao vivo, onde o
   * bookmap divide a tela com outros 4 painéis e precisa caber. Telas onde ele
   * é o elemento principal (modo replay) pedem mais.
   *
   * Não use `flex-1` aqui: o canvas é medido por `clientHeight` e desenhado
   * nesse tamanho — com altura indefinida o pai cresce junto com o canvas, que
   * cresce com o pai, e a página inteira rola sozinha (já ocorreu).
   */
  altura?: string;
  /**
   * Publica a janela realmente visível depois de cada zoom/pan.
   *
   * Existe para quem desenha POR CIMA do canvas (o modo replay desenha setas de
   * entrada, círculos de saída e linhas de POC/HVN). Antes esse overlay usava a
   * faixa do bloco inteiro, então ao dar zoom as marcações continuavam no lugar
   * antigo enquanto o gráfico se movia — o usuário via "os trades não
   * acompanham".
   *
   * Só é chamado quando a faixa MUDA (comparação com a última), porque o
   * desenho roda em rAF e publicar a cada quadro causaria setState em série.
   */
  onFaixa?: (f: FaixaVisivel) => void;
}

/** O que está na tela agora: intervalo de tempo e de preço, em unidades reais. */
export interface FaixaVisivel {
  tIni: number;
  tFim: number;
  pMin: number;
  pMax: number;
}

const JANELAS = [1, 5, 15, 30, 60] as const;

export function Bookmap({
  colunas, versao, janelaMin, cadenciaMs = 300, conectado = false, onStatus, onJanelaChange, className,
  altura = 'clamp(220px,38vh,420px)', onFaixa,
}: BookmapProps) {
  const dados = useRef(colunas);
  dados.current = colunas;
  const estado = useRef({ janelaMin, conectado, onStatus, onFaixa });
  estado.current = { janelaMin, conectado, onStatus, onFaixa };

  const pintarAtual = useRef<((ctx: CanvasRenderingContext2D, w: number, h: number) => void) | null>(null);
  // Guarda a última faixa publicada para não disparar re-render a cada quadro:
  // o desenho roda em rAF (~throttle de `cadenciaMs`), mas o zoom só muda em
  // gesto. Comparar antes de chamar `onFaixa` evita centenas de setState/s.
  const ultimaFaixa = useRef<FaixaVisivel | null>(null);

  const { ref, invalidar } = useCanvas((ctx, w, h) => {
    if (!pintarAtual.current) return;
    pintarAtual.current(ctx, w, h);
  }, cadenciaMs);

  const gestos = useBookmap(dados, janelaMin, ref, invalidar);

  pintarAtual.current = (ctx, w, h) => {
    const { janelaMin: jm, conectado: on, onStatus: cb, onFaixa: pub } = estado.current;
    const cols = dados.current;
    const jan = janela(cols.length, colunasDaJanela(cols, jm), gestos.zoom.current, gestos.pan.current);
    const visiveis = cols.slice(Math.max(0, jan.i0), Math.min(cols.length, jan.i1));
    const { pMin, pMax } = faixaSimples(visiveis);
    gestos.geo.current = { i0: 0, i1: visiveis.length, pMin, pMax };
    desenharBookmap(ctx, w, h, { colunas: visiveis, pMin, pMax, hover: gestos.hover.current, conectado: on });
    cb?.({ colunas: visiveis.length, faixa: `${Math.round(pMin)}–${Math.round(pMax)}` });

    // Publica a janela visível para quem desenha por cima (overlay). Só quando
    // muda de fato: comparar contra a última evita setState a cada quadro.
    if (pub && visiveis.length) {
      const tIni = visiveis[0].ts;
      const tFim = visiveis[visiveis.length - 1].ts;
      const u = ultimaFaixa.current;
      const mudou = !u || u.pMin !== pMin || u.pMax !== pMax || u.tIni !== tIni || u.tFim !== tFim;
      if (mudou) {
        ultimaFaixa.current = { tIni, tFim, pMin, pMax };
        pub({ tIni, tFim, pMin, pMax });
      }
    }
  };

  // `versao` entra aqui DE PROPÓSITO: quando o conteúdo muda mantendo a
  // referência, é o único sinal de que há dado novo para pintar.
  useEffect(() => { invalidar(); }, [invalidar, colunas, janelaMin, versao]);

  return (
    <div className="flex h-full min-h-[320px] w-full flex-col">
      <Cabecalho janelaMin={janelaMin} onJanelaChange={onJanelaChange} />
      {/* ALTURA FIXA, NÃO `flex-1`. O canvas é medido por clientHeight e
          desenhado nesse tamanho; com `flex-1` dentro de um grid de altura
          indefinida o pai crescia junto com o canvas, que crescia com o pai —
          realimentação que levava o bookmap a 1000px num viewport de 437 e
          fazia a página inteira "rolar sozinha" (o scroll acompanhava o
          documento crescendo). Uma altura explícita corta o ciclo porque
          deixa de depender do conteúdo. O valor vem da prop `altura`. */}
      <div className="relative" style={{ height: altura }}>
        <canvas
          ref={ref}
          id="bookmap"
          data-testid="bookmap"
          className={['absolute inset-0 block h-full w-full rounded-lg border border-slate-700 bg-[#0d1117]', className].filter(Boolean).join(' ')}
          onMouseMove={gestos.noMove}
          onMouseDown={gestos.noDown}
          onMouseLeave={gestos.limparHover}
          onDoubleClick={gestos.enquadrar}
        />
      </div>
    </div>
  );
}

/**
 * Só os controles de janela. O título "BOOKMAP" NÃO fica aqui: o <Layout> já
 * desenha o cabeçalho do painel, e os dois juntos apareciam duplicados na tela.
 */
function Cabecalho({ janelaMin, onJanelaChange }: {
  janelaMin: number;
  onJanelaChange?: (m: number) => void;
}) {
  return (
    <div className="mb-1 flex flex-wrap items-center gap-2">
      <div className="ml-auto flex gap-0.5 rounded-md border border-panel-border bg-bg p-0.5">
        {JANELAS.map((m) => (
          <button
            key={m}
            type="button"
            data-bm-min={m}
            aria-pressed={m === janelaMin}
            onClick={() => onJanelaChange?.(m)}
            className={m === janelaMin
              ? 'rounded bg-accent px-2.5 py-1 text-[11px] font-semibold text-white'
              : 'rounded px-2.5 py-1 text-[11px] text-panel-dim hover:bg-panel2 hover:text-panel-txt'}
          >
            {m === 60 ? '1 h' : `${m} min`}
          </button>
        ))}
      </div>
    </div>
  );
}
