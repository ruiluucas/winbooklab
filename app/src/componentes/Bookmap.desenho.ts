// Bookmap.desenho — a passada de pintura (imperativa, sem React).
//
// Recebe o ctx ja com DPR aplicado e as colunas visiveis; desenha heatmap, mid e
// volume agressivo, e delega eixos/legenda/crosshair/tooltip a `eixos.ts`. So as
// colunas visiveis sao pintadas: o custo e proporcional a tela, nao ao historico.
import { TICK, geometria, mL, mT } from './Bookmap.geometria';
import { pintarEixos, pintarLegenda, pintarOverlay } from './Bookmap.eixos';
import { corDe, rgb, tetoDeCor } from './Bookmap.paleta';
import type { Coluna, Hit } from './Bookmap.tipos';

export interface Desenho {
  colunas: Coluna[]; // colunas da janela visivel
  pMin: number;
  pMax: number;
  hover: Hit | null;
  conectado: boolean;
}

export function desenharBookmap(
  ctx: CanvasRenderingContext2D,
  w: number,
  h: number,
  d: Desenho,
): void {
  ctx.fillStyle = '#0d1117';
  ctx.fillRect(0, 0, w, h);
  if (!d.colunas.length) {
    ctx.fillStyle = '#8b949e';
    ctx.font = '13px system-ui, sans-serif';
    ctx.textBaseline = 'top';
    ctx.fillText(
      d.conectado ? 'aguardando dados do core…' : 'desconectado — sem dados do core',
      16, 14,
    );
    return;
  }

  const faixa = { pMin: d.pMin, pMax: d.pMax };
  const { gwT, ghVol, gh, yVol } = geometria(w, h);
  const nLin = Math.round((faixa.pMax - faixa.pMin) / TICK) + 1;
  const ppu = gh / nLin;
  const n = d.colunas.length;
  const cwVis = gwT / n;
  const vmax = tetoDeCor(d.colunas);
  const cache = new Map<string, string>();

  for (let k = 0; k < n; k++) {
    const x = mL + k * cwVis;
    for (const [lado, preco, vol] of d.colunas[k].celulas) {
      const linha = Math.round((faixa.pMax - preco) / TICK);
      if (linha < 0 || linha >= nLin) continue;
      const chave = lado + '|' + vol;
      let cor = cache.get(chave);
      if (!cor) { cor = rgb(corDe(vol, vmax, lado)); cache.set(chave, cor); }
      ctx.fillStyle = cor;
      ctx.fillRect(x, mT + linha * ppu, Math.max(1, cwVis), Math.max(1, ppu));
    }
  }

  pintarMid(ctx, d.colunas, mL, mT, cwVis, ppu, faixa.pMax);
  pintarVolume(ctx, d.colunas, mL, cwVis, gwT, ghVol, yVol);
  pintarEixos(ctx, d.colunas, mL, mT, gwT, gh, yVol, ghVol, faixa);
  pintarLegenda(ctx, vmax);
  pintarOverlay(ctx, d.hover, w, h, gwT);
}

function pintarMid(
  ctx: CanvasRenderingContext2D, cols: Coluna[],
  mLx: number, mTx: number, cwVis: number, ppu: number, pMax: number,
): void {
  ctx.strokeStyle = 'rgba(255,255,255,0.8)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  let iniciou = false;
  for (let k = 0; k < cols.length; k++) {
    const m = cols[k].mid;
    if (m === null || !Number.isFinite(m)) { iniciou = false; continue; }
    const x = mLx + k * cwVis + cwVis / 2;
    const y = mTx + ((pMax - m) / TICK) * ppu + ppu / 2;
    if (!iniciou) { ctx.moveTo(x, y); iniciou = true; } else ctx.lineTo(x, y);
  }
  ctx.stroke();
}

function pintarVolume(
  ctx: CanvasRenderingContext2D, cols: Coluna[],
  mLx: number, cwVis: number, gwT: number, ghVol: number, yVol: number,
): void {
  ctx.fillStyle = 'rgba(13,17,23,0.9)';
  ctx.fillRect(mLx, yVol, gwT, ghVol);
  ctx.strokeStyle = 'rgba(48,54,61,0.9)';
  ctx.lineWidth = 1;
  ctx.beginPath(); ctx.moveTo(mLx, yVol); ctx.lineTo(mLx + gwT, yVol); ctx.stroke();
  const temVolume = cols.some((c) => c.compra || c.venda);
  if (!temVolume) {
    ctx.fillStyle = 'rgba(139,148,158,0.55)';
    ctx.font = '10px system-ui, sans-serif';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText('volume agressivo: o core ainda não manda', mLx + 8, yVol + ghVol / 2);
    return;
  }
  // CLIPPING NO P95, não no máximo.
  // Medido: um único segundo com agressão atípica (abertura, leilão, notícia)
  // chega a 10x a mediana e, com `vmax = max`, achata todas as outras barras
  // em nada — o painel fica vazio com um pico solitário, que é ilegível.
  // Usar o p95 da janela visível normaliza pela distribuição real e deixa o
  // pico estourar o topo do painel (ele é raro, é ele que deve saltar).
  const picoDe = (v: number[]) =>
    v.length ? [...v].sort((a, b) => a - b)[Math.min(v.length - 1, Math.floor(v.length * 0.95))] : 1;
  const vmaxVolP95 = Math.max(1, picoDe(cols.map((c) => Math.max(c.compra, c.venda))));

  const meio = yVol + ghVol / 2;
  const meiaAlt = ghVol / 2 - 2;
  for (let k = 0; k < cols.length; k++) {
    const c = cols[k];
    const x = mLx + k * cwVis;
    // clip no teto: a barra que passa do p95 encosta no topo em vez de
    // reescalar todo o painel
    const hc = Math.min(c.compra / vmaxVolP95, 1) * meiaAlt;
    const hv = Math.min(c.venda / vmaxVolP95, 1) * meiaAlt;
    if (hc > 0.4) { ctx.fillStyle = 'rgba(63,185,80,0.85)'; ctx.fillRect(x, meio - hc, Math.max(1, cwVis), hc); }
    if (hv > 0.4) { ctx.fillStyle = 'rgba(248,81,73,0.85)'; ctx.fillRect(x, meio, Math.max(1, cwVis), hv); }
  }
  ctx.strokeStyle = 'rgba(139,148,158,0.35)';
  ctx.beginPath(); ctx.moveTo(mLx, meio); ctx.lineTo(mLx + gwT, meio); ctx.stroke();
}
