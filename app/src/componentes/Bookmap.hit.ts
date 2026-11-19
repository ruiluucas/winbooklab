// Bookmap.hit — coordenada de tela -> coluna/preco -> celula.
//
// A mesma coluna pode ter bid e ask no mesmo preco (mercado travado); somar
// mistura parede de compra com parede de venda, entao o tooltip mostra os dois
// lados. Sem nivel exato, mostra o mais proximo (ate 2 ticks) marcado como
// "(proximo)".
import { LADO_BID } from '../nucleo/tipos';
import { TICK, geometria, mL, mT } from './Bookmap.geometria';
import type { Coluna, Hit } from './Bookmap.tipos';

export function hitTest(
  mx: number,
  my: number,
  visiveis: Coluna[],
  pMin: number,
  pMax: number,
  w: number,
  h: number,
): Hit | null {
  if (!visiveis.length) return null;
  const { gwT, ghT, gh } = geometria(w, h);
  if (mx < mL || mx > mL + gwT) return null;
  if (my < mT || my > mT + ghT) return null;

  const n = Math.max(1, visiveis.length);
  const cw = gwT / n;
  const idx = Math.min(n - 1, Math.floor((mx - mL) / cw));
  const c = visiveis[idx];
  if (!c) return null;

  const nLin = Math.round((pMax - pMin) / TICK) + 1;
  const ppu = gh / nLin;
  const linha = Math.max(0, Math.min(nLin - 1, Math.floor((my - mT) / ppu)));
  const preco = pMax - linha * TICK;

  let volume: number | null = null;
  let precoAprox: number | null = null;
  let ladoVol: string | null = null;
  let b = 0;
  let a = 0;
  let achou = false;
  for (const [l, p, v] of c.celulas) {
    if (p === preco) { achou = true; if (l === LADO_BID) b += v; else a += v; }
  }
  if (achou) {
    volume = b + a;
    ladoVol = b > 0 && a > 0 ? 'bid+ask' : b >= a ? 'bid' : 'ask';
  } else {
    let melhor = Infinity;
    for (const [l, p, v] of c.celulas) {
      const d = Math.abs(p - preco);
      if (d < melhor) {
        melhor = d; volume = v; precoAprox = p; ladoVol = l === LADO_BID ? 'bid' : 'ask';
      }
    }
    if (precoAprox !== null && melhor > TICK * 2) {
      volume = null; precoAprox = null; ladoVol = null;
    }
  }
  return {
    idx, preco, precoAprox, volume, ladoVol,
    compra: c.compra, venda: c.venda, t: c.ts,
    noVolume: my > mT + gh, x: mx, y: my,
  };
}
