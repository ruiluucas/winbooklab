// Linhas de Volume Profile sobre o bookmap ao vivo.
//
// POR QUE CAMADA SEPARADA
//   `Bookmap.tsx` desenha em canvas e não sabe de VP. Desenhar as linhas lá
//   dentro acoplaria o heatmap ao motor de microestrutura. Aqui é um SVG
//   absoluto por cima, que recebe a faixa de preço já calculada pelo canvas —
//   mesmo padrão do `ReplayCamadas`.
//
// O QUE MOSTRA
//   POC da sessão (azul, contínua) — onde o volume se acumulou hoje.
//   VAH/VAL (âmbar, tracejadas) — as bordas da Value Area de 70%.
//   POC de D-1 (magenta) — referência do pregão anterior. Fica GROSSA e com
//   rótulo "intocado" enquanto `poc_d1_virgem`, ou seja, enquanto o preço de
//   hoje ainda não tocou nela. Depois do toque, volta a ser linha fina: a
//   informação "ainda não testada" deixa de existir.
import type { Microestrutura } from '../nucleo/tipos';

export interface FaixaPreco {
  /** preço no topo do canvas */ pMax: number;
  /** preço na base do canvas */ pMin: number;
  /** altura do canvas em pixels */ altura: number;
}

/** Converte preço -> y do canvas. Fora da faixa devolve null (não desenha). */
export function yDoPreco(preco: number, f: FaixaPreco): number | null {
  if (f.pMax === f.pMin) return null;
  if (preco < f.pMin || preco > f.pMax) return null;
  const frac = (f.pMax - preco) / (f.pMax - f.pMin);
  return frac * f.altura;
}

/** Linhas a desenhar: só as que estão dentro da faixa visível. */
export function linhasVisiveis(m: Microestrutura | null, f: FaixaPreco) {
  if (!m) return [];
  const out: {
    preco: number; y: number; rotulo: string; cor: string;
    tracejada: boolean; grossa: boolean;
  }[] = [];
  const push = (preco: number | null, rotulo: string, cor: string,
                tracejada: boolean, grossa = false) => {
    if (preco === null) return;
    const y = yDoPreco(preco, f);
    if (y === null) return;
    out.push({ preco, y, rotulo, cor, tracejada, grossa });
  };
  // D-1 primeiro: fica por baixo das linhas da sessão.
  push(m.poc_d1, m.poc_d1_virgem ? 'POC D-1 intocado' : 'POC D-1',
       '#e879f9', true, m.poc_d1_virgem);
  push(m.val, 'VAL', '#fbbf24', true);
  push(m.vah, 'VAH', '#fbbf24', true);
  push(m.poc, 'POC', '#38bdf8', false, true);
  return out;
}

export function CamadaVP({
  micro, faixa, largura,
}: {
  micro: Microestrutura | null;
  faixa: FaixaPreco | null;
  largura: number;
}) {
  if (!micro || !faixa || largura <= 0) return null;
  const linhas = linhasVisiveis(micro, faixa);
  if (!linhas.length) return null;

  return (
    <svg
      className="pointer-events-none absolute inset-0"
      width={largura}
      height={faixa.altura}
      aria-hidden
      data-testid="camada-vp"
    >
      {linhas.map((l) => (
        <g key={`${l.rotulo}-${l.preco}`}>
          <line
            x1={0}
            x2={largura}
            y1={l.y}
            y2={l.y}
            stroke={l.cor}
            strokeWidth={l.grossa ? 1.6 : 1}
            strokeDasharray={l.tracejada && !l.grossa ? '5 5' : undefined}
            strokeOpacity={l.grossa ? 0.85 : 0.55}
          />
          <text
            x={4}
            y={l.y - 3}
            fill={l.cor}
            fontSize={10}
            fontFamily="ui-monospace, monospace"
            stroke="#0d1117"
            strokeWidth={3}
            paintOrder="stroke"
          >
            {l.rotulo} {l.preco.toFixed(0)}
          </text>
        </g>
      ))}
    </svg>
  );
}
