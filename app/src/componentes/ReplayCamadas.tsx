/**
 * Camadas desenhadas sobre o canvas: trades e referências de Volume Profile.
 *
 * POR QUE UM <svg> EM CIMA E NÃO PINTAR NO CANVAS
 *    O `Bookmap.tsx` redesenha o canvas em rAF com throttle. Desenhar os
 *    trades lá dentro exigiria passar as listas por 6 arquivos e sincronizar
 *    com o estado de zoom (que vive em refs). Um SVG sobreposto lê o mesmo
 *    bloco e usa as mesmas escalas — e o React só re-renderiza quando o bloco
 *    ou o toggle mudam, não a cada quadro.
 *
 * POR QUE O EIXO X É TEMPO (e não 0..100)
 *    A primeira versão desenhava os retângulos com `x=0 width=100`: uma faixa
 *    atravessando o gráfico inteiro. Isso diz "houve um trade em algum momento
 *    deste bloco", não QUANDO. Com 3 trades no bloco, viravam 3 faixas
 *    sobrepostas e indistinguíveis — o usuário resumiu como "não consigo ver
 *    as entradas e saídas". Agora cada trade ocupa o seu intervalo de tempo
 *    real, então a entrada e a saída têm POSIÇÃO na horizontal.
 *
 * COMO A ESCALA FUNCIONA
 *    O SVG usa `viewBox="0 0 W H"` com W/H em PIXELS (arredondados), medidos
 *    por ResizeObserver no contêiner. Não uso `0 0 100 faixa` com
 *    `preserveAspectRatio="none"` porque isso estica o `stroke-width` junto —
 *    era a causa das linhas quase invisíveis. Aqui a escala é 1:1 com a tela e
 *    `vectorEffect` não é necessário.
 *
 * LIMITAÇÃO: nenhuma conhecida no eixo de escala. A janela visível vem do
 *    `Bookmap.onFaixa`, que publica `{tIni, tFim, pMin, pMax}` a cada gesto de
 *    zoom/pan. Antes desta prop o overlay usava a faixa do bloco inteiro e as
 *    marcações não acompanhavam o zoom.
 */
import { useEffect, useRef, useState } from 'react';
import type { TradeA9 } from './Replay.tipos';
import { mL, mR, mT, geometria } from './Bookmap.geometria';

interface BlocoInfo {
  inicio: string;
  fim: string;
  precoMin: number;
  precoMax: number;
}

function useTamanho() {
  const ref = useRef<HTMLDivElement>(null);
  const [tam, setTam] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = ref.current;
    if (!el) return;
    const medir = () => setTam({ w: el.clientWidth, h: el.clientHeight });
    medir();
    const ro = new ResizeObserver(medir);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);
  return { ref, tam };
}

const ts = (iso: string) => new Date(iso).getTime() / 1000;

export function Camadas({
  refDia, trades, bloco, faixa: faixaVisivel, perfilDev, mostrarDev, mostrarRef,
}: {
  refDia: { poc: number; hvn: number[]; lvn: number[] } | null;
  trades: TradeA9[];
  bloco: BlocoInfo | null;
  /**
   * Janela REALMENTE visível no canvas (publicada pelo `Bookmap.onFaixa`).
   * Enquanto for `null` — primeira pintura, antes do primeiro quadro — cai na
   * faixa do bloco, que é o palpite seguro.
   */
  faixa?: { tIni: number; tFim: number; pMin: number; pMax: number } | null;
  /** Perfil desenvolvido do dia: POC/HVN/LVN recalculados a cada ~30 s. */
  perfilDev?: { ts: number; poc: number; hvn: number[]; lvn: number[] }[];
  mostrarDev?: boolean;
  mostrarRef?: boolean;
}) {
  const { ref, tam } = useTamanho();
  const { w, h } = tam;

  // ───── escalas: PRECISAM casar com as do Bookmap.desenho
  //
  // O canvas não pinta de 0..w / 0..h. Ele reserva margens (mL=8 à esquerda,
  // mR=68 para o eixo de preço à direita, mT=8 no topo, mB=24 para o eixo de
  // tempo) e separa 18% da altura para o histograma de volume. A área do
  // heatmap é exatamente `x: mL .. w-mR`, `y: mT .. mT+gh`.
  //
  // A primeira versão usava 0..w e 0..h: as marcações ficavam deslocadas
  // ~8 px à esquerda e a faixa de preço era esticada sobre o histograma, então
  // entrada e saída não caíam sobre a linha de preço.
  const geo = geometria(w, h);
  const xEsq = mL;
  const xDir = Math.max(mL + 1, w - mR);
  const larguraPlot = xDir - xEsq;
  const yTopo = mT;
  const alturaPlot = Math.max(1, geo.gh);

  // ───── escala: usa a janela VISÍVEL quando disponível.
  //
  // Antes usava sempre a faixa do bloco inteiro (t0..t1, precoMin..precoMax).
  // Com zoom, o canvas passa a desenhar um subconjunto e o overlay continuava
  // na escala antiga: o gráfico movia e as marcações ficavam paradas.
  // `faixaVisivel` vem do `Bookmap.onFaixa` e manda quando existe.
  const t0 = faixaVisivel?.tIni ?? (bloco ? ts(bloco.inicio) : 0);
  const t1 = faixaVisivel?.tFim ?? (bloco ? ts(bloco.fim) : 1);
  const dur = Math.max(1e-6, t1 - t0);
  const pMin = faixaVisivel?.pMin ?? bloco?.precoMin ?? 0;
  const pMax = faixaVisivel?.pMax ?? bloco?.precoMax ?? 1;
  const amplitude = Math.max(1e-6, pMax - pMin);

  const X = (t: number) => xEsq + ((t - t0) / dur) * larguraPlot;
  const Y = (p: number) => yTopo + ((pMax - p) / amplitude) * alturaPlot;

  return (
    <div ref={ref} className="pointer-events-none absolute inset-0">
      {w > 0 && bloco && (
        <svg width={w} height={h} className="absolute inset-0" aria-hidden>
          {/* ───── PERFIL DESENVOLVIDO: POC/HVN/LVN que se movem com o dia.
              Cada ponto do `perfilDev` vale do seu ts até o próximo. Desenho em
              SEGMENTOS horizontais: a linha "pula" de nível quando o POC muda,
              em vez de interpolar — interpolar inventaria um valor que nunca
              existiu. Só entram pontos dentro da janela visível (padStart). */}
          {mostrarDev && (perfilDev?.length ?? 0) > 1 && (() => {
            const vis = (perfilDev ?? []).filter((p) => p.ts >= t0 && p.ts <= t1);
            if (vis.length < 2) return null;
            const segs: { x1: number; x2: number; p: number; cor: string; dash?: string }[] = [];
            for (let i = 0; i < vis.length - 1; i++) {
              const a = vis[i];
              const b = vis[i + 1];
              const x1 = X(a.ts);
              const x2 = X(b.ts);
              if (a.poc >= pMin && a.poc <= pMax)
                segs.push({ x1, x2, p: a.poc, cor: '#38bdf8' });
              // HVN do instante — só o primeiro de cada ponto, para não poluir
              for (const hv of a.hvn.slice(0, 4))
                if (hv >= pMin && hv <= pMax)
                  segs.push({ x1, x2, p: hv, cor: '#fbbf24', dash: '3 4' });
              for (const lv of a.lvn.slice(0, 4))
                if (lv >= pMin && lv <= pMax)
                  segs.push({ x1, x2, p: lv, cor: '#64748b', dash: '1 5' });
            }
            return (
              <g>
                {segs.map((s, i) => (
                  <line key={`d${i}`} x1={s.x1} x2={s.x2} y1={Y(s.p)} y2={Y(s.p)}
                        stroke={s.cor} strokeWidth={s.dash ? 0.9 : 1.6}
                        strokeDasharray={s.dash} strokeOpacity={s.dash ? 0.55 : 0.85} />
                ))}
                {/* marcador do POC atual (último ponto visível) */}
                {(() => {
                  const ult = vis[vis.length - 1];
                  if (ult.poc < pMin || ult.poc > pMax) return null;
                  return (
                    <g>
                      <circle cx={X(ult.ts)} cy={Y(ult.poc)} r={3.2}
                              fill="#0d1117" stroke="#38bdf8" strokeWidth={2} />
                      <text x={Math.min(X(ult.ts) + 6, w - 60)} y={Y(ult.poc) - 5}
                            fill="#38bdf8" fontSize={10}
                            fontFamily="ui-monospace, monospace" fontWeight={700}
                            stroke="#0d1117" strokeWidth={3} paintOrder="stroke">
                        POC {ult.poc.toFixed(0)}
                      </text>
                    </g>
                  );
                })()}
              </g>
            );
          })()}

          {/* ───── referências FIXAS do dia anterior (opcional, contexto) */}
          {mostrarRef && refDia?.poc != null && refDia.poc >= pMin && refDia.poc <= pMax && (
            <line x1={xEsq} x2={xDir} y1={Y(refDia.poc)} y2={Y(refDia.poc)}
                  stroke="#38bdf8" strokeWidth={1} strokeOpacity={0.30} strokeDasharray="8 6" />
          )}
          {mostrarRef && refDia?.hvn.map((hv) =>
            hv >= pMin && hv <= pMax ? (
              <line key={`h${hv}`} x1={xEsq} x2={xDir} y1={Y(hv)} y2={Y(hv)}
                    stroke="#fbbf24" strokeWidth={0.8} strokeDasharray="4 4"
                    strokeOpacity={0.25} />
            ) : null,
          )}
          {mostrarRef && refDia?.lvn.map((lv) =>
            lv >= pMin && lv <= pMax ? (
              <line key={`l${lv}`} x1={xEsq} x2={xDir} y1={Y(lv)} y2={Y(lv)}
                    stroke="#64748b" strokeWidth={0.6} strokeDasharray="2 5"
                    strokeOpacity={0.25} />
            ) : null,
          )}

          {/* ───── trades: cada um no SEU intervalo de tempo */}
          {trades
            // com zoom, só os trades que tocam a janela visível; os de fora
            // desenhariam coordenadas negativas (ou além da largura) e o
            // contorno apareceria colado na borda fingindo um trade ali.
            .filter((t) => ts(t.ts_saida) >= t0 && ts(t.ts_entrada) <= t1)
            .map((t) => {
            const ok = t.pontos_liquidos > 0;
            const cor = ok ? '#10b981' : '#ef4444';
            const xe = X(ts(t.ts_entrada));
            const xs = X(ts(t.ts_saida));
            const ye = Y(t.entrada);
            const ys = Y(t.saida);

            const risco = t.risco_pts || 0;
            const stop = t.entrada - t.direcao * risco;
            const alvo = t.entrada + t.direcao * risco;
            const noRange = (p: number) => p >= pMin && p <= pMax;

            // Um trade do A9 dura SEGUNDOS (medido: 12 s, 42 s, 4 s) num bloco
            // de 30 min — 4 s = 1,6 px numa largura de 708. Por isso a caixa
            // quase desaparecia. Mantenho a posição HONESTA (`xe`, `xs` nas
            // coordenadas reais) e garanto só uma largura mínima visível para
            // o contorno não sumir. Se esticar a caixa, ela mentiria sobre
            // quando o trade terminou.
            //
            // PISO DE 12 px, não 6: com 6 o retângulo virava um traço e o Rui
            // não conseguia distinguir caixa de linha de entrada. 12 px é a
            // menor largura em que a cor de fundo (alvo/stop) se lê como
            // BLOCO, mantendo a âncora no instante real da entrada.
            const larg = Math.max(12, Math.abs(xs - xe));
            const x0 = Math.min(xe, xs);
            const y0 = Math.min(ye, ys);
            // altura mínima 10 px: um trade de 2 pts num bloco de 400 pts de
            // amplitude daria 1 px e a caixa colapsaria numa linha
            const alt = Math.max(10, Math.abs(ys - ye));

            return (
              <g key={`${t.sessao_id}-${t.ordem_na_sessao}`}>
                {/* caixa do trade — preenchimento forte: é ELE que o usuário
                    lê como "esta operação deu alvo/stop". Com opacity 0.22
                    sobre o heatmap escuro o bloco sumia. */}
                <rect x={x0} y={y0} width={larg} height={alt}
                      fill={cor} fillOpacity={0.45}
                      stroke={cor} strokeOpacity={1} strokeWidth={1.8} />

                {/* linha de entrada, ancorada em xe */}
                <line x1={xe} x2={Math.max(xs, xe + 12)} y1={ye} y2={ye}
                      stroke="#ffffff" strokeWidth={1.6} strokeOpacity={0.95} />

                {/* linha de saída (tracejada) — distingue onde terminou */}
                <line x1={xe} x2={Math.max(xs, xe + 12)} y1={ys} y2={ys}
                      stroke={cor} strokeWidth={2.2} strokeOpacity={1}
                      strokeDasharray="4 2" />

                {/* triângulo de ENTRADA — 14 px para ser visível a 700 px */}
                <path
                  d={t.direcao > 0
                    ? `M ${xe} ${ye - 4} l 14 0 l -7 13 z`
                    : `M ${xe} ${ye + 4} l 14 0 l -7 -13 z`}
                  fill={cor} stroke="#0d1117" strokeWidth={0.8}
                />

                {/* círculo de SAÍDA */}
                <circle cx={xs} cy={ys} r={6}
                        fill="#0d1117" stroke={cor} strokeWidth={2.2} />

                {/* stop e alvo: curtos, ancorados ao trade */}
                {risco > 0 && noRange(stop) && (
                  <line x1={xe} x2={Math.max(xs, xe + 20)} y1={Y(stop)} y2={Y(stop)}
                        stroke="#ef4444" strokeWidth={1.5} strokeDasharray="3 3"
                        strokeOpacity={0.9} />
                )}
                {risco > 0 && noRange(alvo) && (
                  <line x1={xe} x2={Math.max(xs, xe + 20)} y1={Y(alvo)} y2={Y(alvo)}
                        stroke="#10b981" strokeWidth={1.5} strokeDasharray="3 3"
                        strokeOpacity={0.9} />
                )}

                {/* rótulo: número e resultado, com halo escuro para ler sobre o heatmap */}
                <text x={xe + 16} y={ye + 5} fill={cor} fontSize={13}
                      fontFamily="ui-monospace, monospace" fontWeight={700}
                      stroke="#0d1117" strokeWidth={3} paintOrder="stroke">
                  #{t.ordem_na_sessao}
                </text>
                <text x={xe + 16} y={ye + 22} fill={cor} fontSize={12}
                      fontFamily="ui-monospace, monospace" fontWeight={700}
                      stroke="#0d1117" strokeWidth={3} paintOrder="stroke">
                  {t.pontos_liquidos > 0 ? '+' : ''}{t.pontos_liquidos.toFixed(0)}
                </text>
              </g>
            );
          })}
        </svg>
      )}
    </div>
  );
}