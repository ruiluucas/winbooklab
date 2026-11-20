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
 * LIMITAÇÃO CONHECIDA: o eixo Y usa a faixa de preço do BLOCO, não a do zoom
 *    atual do Bookmap. Depois de um zoom vertical forte, as marcações podem
 *    não coincidir com a linha de preço. Sincronizar exigiria o Bookmap
 *    publicar a faixa visível (o `onStatus` já a expõe como texto).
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
  refDia, trades, bloco,
}: {
  refDia: { poc: number; hvn: number[]; lvn: number[] } | null;
  trades: TradeA9[];
  bloco: BlocoInfo | null;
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

  // escala horizontal = tempo do bloco; vertical = faixa de preço do bloco
  const t0 = bloco ? ts(bloco.inicio) : 0;
  const t1 = bloco ? ts(bloco.fim) : 1;
  const dur = Math.max(1, t1 - t0);
  const pMin = bloco?.precoMin ?? 0;
  const pMax = bloco?.precoMax ?? 1;
  const faixa = Math.max(1, pMax - pMin);

  const X = (t: number) => xEsq + ((t - t0) / dur) * larguraPlot;
  const Y = (p: number) => yTopo + ((pMax - p) / faixa) * alturaPlot;

  return (
    <div ref={ref} className="pointer-events-none absolute inset-0">
      {w > 0 && bloco && (
        <svg width={w} height={h} className="absolute inset-0" aria-hidden>
          {/* ───── referências de Volume Profile (linhas finas, discretas) */}
          {refDia?.poc != null && refDia.poc >= pMin && refDia.poc <= pMax && (
            <line x1={xEsq} x2={xDir} y1={Y(refDia.poc)} y2={Y(refDia.poc)}
                  stroke="#38bdf8" strokeWidth={1} strokeOpacity={0.55} />
          )}
          {refDia?.hvn.map((hv) =>
            hv >= pMin && hv <= pMax ? (
              <line key={`h${hv}`} x1={xEsq} x2={xDir} y1={Y(hv)} y2={Y(hv)}
                    stroke="#fbbf24" strokeWidth={0.8} strokeDasharray="4 4"
                    strokeOpacity={0.45} />
            ) : null,
          )}
          {refDia?.lvn.map((lv) =>
            lv >= pMin && lv <= pMax ? (
              <line key={`l${lv}`} x1={xEsq} x2={xDir} y1={Y(lv)} y2={Y(lv)}
                    stroke="#64748b" strokeWidth={0.6} strokeDasharray="2 5"
                    strokeOpacity={0.4} />
            ) : null,
          )}

          {/* ───── trades: cada um no SEU intervalo de tempo */}
          {trades.map((t) => {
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
            const larg = Math.max(6, Math.abs(xs - xe));
            const x0 = Math.min(xe, xs);
            const y0 = Math.min(ye, ys);
            const alt = Math.max(4, Math.abs(ys - ye));

            return (
              <g key={`${t.sessao_id}-${t.ordem_na_sessao}`}>
                {/* caixa do trade */}
                <rect x={x0} y={y0} width={larg} height={alt}
                      fill={cor} fillOpacity={0.22}
                      stroke={cor} strokeOpacity={0.9} strokeWidth={1.2} />

                {/* linha de entrada, ancorada em xe */}
                <line x1={xe} x2={Math.max(xs, xe + 6)} y1={ye} y2={ye}
                      stroke={cor} strokeWidth={2.4} strokeOpacity={0.95} />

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