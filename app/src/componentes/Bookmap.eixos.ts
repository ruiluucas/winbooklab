// Bookmap.eixos — eixos, legendas e a camada por cima (crosshair + tooltip).
//
// Ordem de pintura: eixos de preco (direita) e tempo (embaixo, BRT), legenda de
// cor (duas rampas) e, por ultimo, crosshair e tooltip, que cobrem tudo.
import { LADO_ASK, LADO_BID } from '../nucleo/tipos';
import { mL, mB, mT, TICK } from './Bookmap.geometria';
import { corDe, rgb } from './Bookmap.paleta';
import type { Coluna, Hit } from './Bookmap.tipos';

const fmt = (t: number) =>
  new Date(t * 1000).toLocaleTimeString('pt-BR', {
    hour: '2-digit', minute: '2-digit', second: '2-digit',
    timeZone: 'America/Sao_Paulo',
  });

export function pintarEixos(
  ctx: CanvasRenderingContext2D,
  cols: Coluna[],
  mLx: number, mTx: number, gwT: number, gh: number, yVol: number, ghVol: number,
  faixa: { pMin: number; pMax: number },
): void {
  ctx.fillStyle = '#8b949e';
  ctx.font = '10px ui-monospace, monospace';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'middle';
  for (let k = 0; k <= 5; k++) {
    const y = mTx + gh * (k / 5);
    const preco = faixa.pMax - (faixa.pMax - faixa.pMin) * (k / 5);
    ctx.fillText(String(Math.round(preco / TICK) * TICK), mLx + gwT + 6, y);
  }
  ctx.textBaseline = 'top';
  const nT = 6;
  const visiveis = cols.length;
  for (let k = 0; k <= nT; k++) {
    const idx = Math.min(visiveis - 1, Math.round((visiveis - 1) * k / nT));
    const t = cols[idx].ts;
    if (!t) continue;
    ctx.textAlign = k === 0 ? 'left' : k === nT ? 'right' : 'center';
    ctx.fillText(fmt(t), mLx + gwT * (k / nT), yVol + ghVol + 4);
  }
}

export function pintarLegenda(ctx: CanvasRenderingContext2D, vmax: number): void {
  const lgW = 78;
  const lgH = 6;
  let lgY = mT + 4;
  for (const [lado, nome] of [[LADO_BID, 'bid'], [LADO_ASK, 'ask']] as const) {
    const lgX = mL + 4;
    for (let i = 0; i < lgW; i++) {
      ctx.fillStyle = rgb(corDe((i / lgW) * vmax, vmax, lado));
      ctx.fillRect(lgX + i, lgY, 1, lgH);
    }
    ctx.strokeStyle = 'rgba(139,148,158,0.4)';
    ctx.lineWidth = 1;
    ctx.strokeRect(lgX + 0.5, lgY + 0.5, lgW, lgH);
    ctx.fillStyle = '#8b949e';
    ctx.font = '9px system-ui, sans-serif';
    ctx.textAlign = 'left';
    ctx.textBaseline = 'middle';
    ctx.fillText(nome, lgX + lgW + 5, lgY + lgH / 2);
    lgY += lgH + 4;
  }
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  ctx.fillText(`0 → ${Math.round(vmax)}`, mL + 4, lgY + 2);
}

export function pintarOverlay(
  ctx: CanvasRenderingContext2D, hv: Hit | null, w: number, h: number, gwT: number,
): void {
  if (!hv) return;
  ctx.strokeStyle = 'rgba(79,140,255,0.45)';
  ctx.lineWidth = 1;
  ctx.setLineDash([3, 3]);
  ctx.beginPath();
  ctx.moveTo(hv.x, mT); ctx.lineTo(hv.x, h - mB);
  ctx.moveTo(mL, hv.y); ctx.lineTo(mL + gwT, hv.y);
  ctx.stroke();
  ctx.setLineDash([0]);
  pintarTooltip(ctx, hv, w, h);
}

function pintarTooltip(ctx: CanvasRenderingContext2D, hv: Hit, w: number, h: number): void {
  if (!hv.t) return;
  const texto = hv.noVolume
    ? `compra ${Math.round(hv.compra ?? 0)} · venda ${Math.round(hv.venda ?? 0)}`
    : hv.volume === null
      ? `preço ${hv.preco} · sem nível`
      : `preço ${hv.precoAprox ?? hv.preco} · ${hv.ladoVol || ''} ${Math.round(hv.volume)}` +
        (hv.precoAprox ? ' (próximo)' : '');
  const linhas = [fmt(hv.t), texto];
  ctx.font = '11px ui-monospace, monospace';
  const larg = Math.max(...linhas.map((l) => ctx.measureText(l).width)) + 14;
  const alt = linhas.length * 14 + 8;
  // Posiciona no lado oposto ao cursor para nao cobrir o dado.
  let bx = hv.x + 14;
  let by = hv.y + 14;
  if (bx + larg > w - 6) bx = hv.x - larg - 14;
  if (bx < 4) bx = 4;
  if (by + alt > h - 6) by = hv.y - alt - 14;
  if (by < 4) by = 4;

  ctx.fillStyle = 'rgba(22,28,41,0.96)';
  ctx.strokeStyle = 'rgba(79,140,255,0.7)';
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.roundRect(bx, by, larg, alt, 5);
  ctx.fill(); ctx.stroke();

  ctx.fillStyle = '#e6ebf5';
  ctx.textAlign = 'left';
  ctx.textBaseline = 'top';
  linhas.forEach((l, i) => ctx.fillText(l, bx + 7, by + 5 + i * 14));
}
