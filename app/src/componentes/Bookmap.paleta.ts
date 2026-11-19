// Bookmap.paleta — escala de cor do heatmap.
//
// Duas rampas: BID (compra, abaixo do mid) e ASK (venda, acima). Pintar os dois
// com a mesma cor esconde a informacao mais util: onde esta cada parede.
// Percentil 98 das celulas VISIVEIS (nao o maximo) + raiz quarta: profundidade
// tem cauda longa (uma parede sozinha domina) e escala linear vira bloco
// laranja uniforme.
import { LADO_BID } from '../nucleo/tipos';
import type { Coluna } from './Bookmap.tipos';

const PAL_BID: readonly (readonly number[])[] = [
  [13, 17, 23], [8, 44, 76], [12, 70, 118], [16, 100, 150],
  [22, 130, 160], [45, 160, 140], [90, 190, 110], [170, 210, 90], [230, 230, 120],
];
const PAL_ASK: readonly (readonly number[])[] = [
  [13, 17, 23], [70, 20, 24], [110, 28, 30], [150, 42, 38],
  [190, 66, 44], [220, 100, 48], [240, 140, 52], [250, 185, 70], [255, 225, 130],
];
const N_PAL = 8;

export function corDe(valor: number, vmax: number, lado: number): number[] {
  const P = lado === LADO_BID ? PAL_BID : PAL_ASK;
  if (!(valor > 0)) return P[0].slice();
  let x = Math.sqrt(Math.sqrt(valor / vmax)); // raiz quarta: prof. tem cauda longa
  if (x > 1) x = 1;
  const f = x * N_PAL;
  const i = Math.min(N_PAL - 1, Math.floor(f));
  const t = f - i;
  const a = P[i];
  const b = P[i + 1];
  return [
    (a[0] + (b[0] - a[0]) * t) | 0,
    (a[1] + (b[1] - a[1]) * t) | 0,
    (a[2] + (b[2] - a[2]) * t) | 0,
  ];
}

export function rgb(c: number[]): string {
  return `rgb(${c[0]},${c[1]},${c[2]})`;
}

// Teto de cor: percentil 98 das celulas visiveis, com amostragem acima de 12k.
export function tetoDeCor(colunas: Coluna[]): number {
  const vals: number[] = [];
  for (const c of colunas) for (const cel of c.celulas) vals.push(cel[2]);
  if (!vals.length) return 1;
  const passo = vals.length > 12000 ? Math.floor(vals.length / 12000) : 1;
  const amostra: number[] = [];
  for (let i = 0; i < vals.length; i += passo) amostra.push(vals[i]);
  amostra.sort((a, b) => a - b);
  const q = amostra[Math.floor(amostra.length * 0.98)];
  return q > 0 ? q : 1;
}
