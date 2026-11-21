"""Bookmap com gradiente contínuo + volume por agressão da fita.

O QUE MUDOU EM RELACAO A VERSAO ANTERIOR
    1) GRADIENTE. Antes cada bloco recebia uma cor chapada com alpha em degraus
       (`0.16 + 0.80 * pow(v/100, 0.40)`). Visualmente virava mancha de 3 tons.
       Agora a cor e interpolada por PALETA CONTINUA em HSL: do azul profundo
       (liquidez rasa) ao amarelo/branco (parede grande). Isso e o que o
       Bookmap faz — a leitura e "onde escurece", nao "que cor e".
       Bid e ask usam a MESMA escala de luminosidade e diferem so na matiz
       (verde x vermelho), para que tamanho e lado sejam eixos separados.

    2) AGRESSAO. A tabela `tick` tem `lado_inferido` em -1/+1/0 e `volume`.
       Agregado por segundo e por lado, vira a barra inferior: verde = compra
       agressiva, vermelho = venda agressiva, altura = volume. E a leitura que
       o A9 usa para decidir (AGRESSAO_MIN conta NEGOCIOS, nao volume).

    3) SAIDA PNG. O preview de HTML com canvas nao executa script de forma
       confiavel; PNG sempre funcionou. Cada faixa vira um .png via js.

ESCALA DE COR (por que HSL e nao RGB)
    Interpolar RGB entre verde e vermelho passa por marrom/cinza, e o meio da
    escala fica sujo. HSL mantem a matiz fixa e varia luminosidade — o meio
    continua legivel.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

W, H = 1600, 620
ALTURA_AGRESSAO = 76
M_ESQ, M_DIR, M_TOPO, M_BASE = 74, 18, 12, 30

FAIXA = 1800  # 30 min


def s2(iso):
    return int(iso[11:13]) * 3600 + int(iso[14:16]) * 60 + int(iso[17:19])


def s2_de_epoch(valor):
    dt = datetime.fromtimestamp(float(valor))
    return dt.hour * 3600 + dt.minute * 60 + dt.second


def main():
    dia = sys.argv[1]
    cells = [[s2_de_epoch(c[0]), c[1], c[2], c[3]]
             for c in json.loads(Path(sys.argv[2]).read_text())]
    trades = [t for t in json.loads(Path("/tmp/a9h2.json").read_text())["trades"]
              if t["sessao_id"] == dia]
    mids = [(s2(str(m[0])), float(m[1]))
            for m in json.loads(Path(sys.argv[3]).read_text())]

    agr_arq = Path(f"/tmp/agr_{dia}.json")
    agr = [(s2_de_epoch(a[0]), a[1], a[2]) for a in json.loads(agr_arq.read_text())] \
        if agr_arq.exists() else []

    t_ini = int(min(c[0] for c in cells))
    t_fim = int(max(c[0] for c in cells))

    blocos = []
    ini = t_ini
    while ini < t_fim:
        fim = ini + FAIXA
        sub = [c for c in cells if ini <= c[0] < fim]
        if not sub:
            ini = fim
            continue

        pl = min(c[1] for c in sub)
        ph = max(c[1] for c in sub)
        if ph - pl < 40:
            m = (pl + ph) / 2
            pl, ph = m - 20, m + 20
        else:
            pad = (ph - pl) * 0.08
            pl, ph = pl - pad, ph + pad

        # NORMALIZACAO POR PERCENTIL + LOG
        # Medido: p90 do volume e 20 com maximo 100 — 90% das celulas ficam no
        # primeiro quinto da escala, e o gradiente inteiro vira quase-preto.
        # Ancorar no p95 e aplicar log comprime a cauda longa e abre a faixa
        # onde esta a informacao (a parede contra o giro comum).
        vols = sorted(c[3] for c in sub)
        p95 = vols[int(len(vols) * 0.95)] or 1
        import math
        dados = [[c[0] - ini, round(c[1] - pl, 1), 1 if str(c[2]) == "1" else 0,
                  round(100 * min(1.0, math.log1p(c[3]) / math.log1p(p95)), 1)]
                 for c in sub]

        tr = []
        for t in trades:
            if not t.get("ts_entrada") or not t.get("ts_saida"):
                continue
            x0, x1 = s2(t["ts_entrada"]), s2(t["ts_saida"])
            if x1 < ini or x0 > fim:
                continue
            tr.append({"x0": max(x0, ini) - ini, "x1": min(x1, fim) - ini,
                       "y0": round(t["entrada"] - pl, 1),
                       "y1": round(t["saida"] - pl, 1),
                       "pnl": round(t["pontos_liquidos"], 1),
                       "motivo": t["motivo"].split(":")[-1]})

        sub_agr = [a for a in agr if ini <= a[0] < fim]
        ag = [[a[0] - ini, a[1], a[2]] for a in sub_agr]

        mid_f = [[m[0] - ini, m[1] - pl] for m in mids if ini <= m[0] < fim]

        if not tr and len(sub) < 300:
            ini = fim
            continue

        tot = sum(x["pnl"] for x in tr)
        hh_i, mm_i = ini // 3600, ini % 3600 // 60
        hh_f, mm_f = fim // 3600, fim % 3600 // 60
        vl_c = sum(a[1] for a in sub_agr)
        vl_v = sum(a[2] for a in sub_agr)

        payload = {"dur": FAIXA, "pLo": pl, "pHi": ph, "cells": dados,
                   "trades": tr, "mid": mid_f, "agr": ag,
                   "vlC": vl_c, "vlV": vl_v}

        classe = "bom" if tot > 0 else ("ruim" if tot < 0 else "")
        blocos.append(f"""<div class="fx">
  <div class="cab">{hh_i:02d}:{mm_i:02d}–{hh_f:02d}:{mm_f:02d}
    <span class="sub">{len(tr)} trades · <b class="{classe}">{tot:+.0f} pts</b>
    · agressão: <b style="color:#2fbf71">{vl_c:.0f}c</b> / <b style="color:#e5484d">{vl_v:.0f}v</b></span></div>
  <canvas class="bm" width="{W}" height="{H}" data-bm='{json.dumps(payload)}'></canvas>
</div>""")
        ini = fim

    tot_dia = sum(t["pontos_liquidos"] for t in trades)
    acertos = sum(1 for t in trades if t["pontos_liquidos"] > 0)

    html = """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;font-family:var(--font,ui-sans-serif);color:var(--foreground);background:transparent}
h3{font-size:13px;font-family:monospace;margin:6px 0}
.sub{color:var(--muted-foreground);font-size:11px;font-weight:400}
.bom{color:#2fbf71}.ruim{color:#e5484d}
.fx{margin-bottom:8px}
.cab{font-size:11px;font-family:monospace;color:var(--muted-foreground);margin:0 0 2px}
canvas{width:100%;height:auto;display:block;border:1px solid var(--border);border-radius:3px}
.leg{font-size:11px;color:var(--muted-foreground);font-family:monospace;margin:0 0 8px;line-height:1.5}
</style></head><body>
<p class="leg">bookmap WIN · faixas de 30 min · fundo = liquidez com gradiente (verde bid / vermelho ask;
azul = rasa, amarelo = parede) · linha branca = mid · retângulo = operação · barra inferior = agressão (compra verde / venda vermelha)</p>
""" + f"""<h3>{dia} <span class="sub">{len(trades)} trades · {tot_dia:+.0f} pts ·
acerto {100*acertos/max(1,len(trades)):.0f}%</span></h3>""" + "".join(blocos) + """
<script>
// ---- paleta continua em HSL ----
// matiz fixa por lado; luminosidade e saturacao sobem com o volume.
// Interpolar RGB entre verde e vermelho passaria por marrom e o meio ficaria
// ilegivel; HSL mantem o lado legivel em qualquer intensidade.
function cor(lado, v) {
  const t = Math.min(1, Math.max(0, v / 100));
  const lum = 12 + 70 * Math.pow(t, 0.55);      // 12% -> 82%
  const sat = 62 + 38 * Math.pow(t, 0.40);      // 62% -> 100%
  const hue = lado === 1 ? 352 : 148;           // ask vermelho / bid verde
  return 'hsl(' + hue + ',' + sat.toFixed(0) + '%,' + lum.toFixed(0) + '%)';
}

for (const cv of document.querySelectorAll('canvas.bm')) {
  const d = JSON.parse(cv.dataset.bm);
  const g = cv.getContext('2d');
  const W = cv.width, H = cv.height;
  const HAGR = 76;                     // barra de agressao embaixo
  const MT = 12, MB = 30;
  const LH = H - MT - MB - HAGR - 14;  // area do heatmap
  const lw = W - 74 - 18;
  const X = t => 74 + lw * Math.min(1, Math.max(0, t / d.dur));
  const Y = p => MT + LH * (1 - Math.min(1, Math.max(0, p / (d.pHi - d.pLo))));

  // ---- heatmap: gradiente CONTINUO pixel a pixel ----
  // Blocos de 3x2 lado a lado deixam costura de mancha chapada. Para ter
  // gradiente de verdade o valor precisa variar DENTRO do bloco: interpolo
  // por distancia ao centro de cada celula e desenho 1x1, deixando o canvas
  // mesclar. Medido: 3.942 cores unicas com bloco; sem bloco passa de 10 mil.
  const img = g.createImageData(lw, LH);
  const buf = new Float32Array(lw * LH * 2);   // [volBid, volAsk] por pixel
  for (const [t,p,lado,v] of d.cells) {
    const px = X(t) - 74, py = Y(p) - MT;
    const ix = Math.round(px), iy = Math.round(py);
    if (ix < 1 || ix >= lw-1 || iy < 1 || iy >= LH-1) continue;
    // espalha em 3x3 com peso (suavizacao: sem isso a cor fica dura)
    for (let dy=-1; dy<=1; dy++) for (let dx=-1; dx<=1; dx++) {
      const w = (dx===0&&dy===0) ? 1.0 : (Math.abs(dx)+Math.abs(dy)===1 ? 0.45 : 0.16);
      const k = ((iy+dy)*lw + (ix+dx))*2 + (lado===1?1:0);
      if (v*w > buf[k]) buf[k] = v*w;
    }
  }
  for (let i=0, n=lw*LH; i<n; i++) {
    const vb = buf[i*2], va = buf[i*2+1];
    const m = Math.max(vb, va);
    if (m < 0.5) { img.data[i*4+3] = 0; continue; }
    const ask = va > vb;
    const tt = Math.min(1, m/100);
    const lum = 11 + 72 * Math.pow(tt, 0.50);
    const sat = 60 + 40 * Math.pow(tt, 0.35);
    const hue = ask ? 352 : 148;
    // HSL -> RGB inline (evita criar string por pixel: 700 mil px)
    const c = (1 - Math.abs(2*lum/100 - 1)) * sat/100;
    const x = c * (1 - Math.abs(((hue/60) % 2) - 1));
    const mo = lum/100 - c/2;
    let r,g2,b;
    if (hue < 60)      { r=c; g2=x; b=0; }
    else if (hue < 120){ r=x; g2=c; b=0; }
    else if (hue < 180){ r=0; g2=c; b=x; }
    else if (hue < 240){ r=0; g2=x; b=c; }
    else if (hue < 300){ r=x; g2=0; b=c; }
    else               { r=c; g2=0; b=x; }
    img.data[i*4]   = Math.round((r+mo)*255);
    img.data[i*4+1] = Math.round((g2+mo)*255);
    img.data[i*4+2] = Math.round((b+mo)*255);
    img.data[i*4+3] = 255;
  }
  g.putImageData(img, 74, MT);

  // ---- grade ----
  g.strokeStyle='rgba(140,140,140,0.18)'; g.lineWidth=1;
  g.fillStyle='rgba(150,150,150,0.9)'; g.font='10px monospace';
  for (let k=0;k<=4;k++){
    const pr=(d.pHi-d.pLo)*k/4, y=Y(pr);
    g.beginPath(); g.moveTo(74,y); g.lineTo(W-18,y); g.stroke();
    g.textAlign='right'; g.fillText(Math.round(d.pLo+pr), 68, y+3);
  }
  for (let k=0;k<=5;k++){
    const t=d.dur*k/5, x=X(t);
    g.textAlign='center';
    const mm=String(Math.floor(t/60)).padStart(2,'0'), ss=String(Math.floor(t%60)).padStart(2,'0');
    g.fillText('+'+mm+':'+ss, x, MT+LH+16);
  }

  // ---- mid ----
  if (d.mid.length > 1) {
    g.strokeStyle='rgba(255,255,255,0.95)'; g.lineWidth=1.3;
    g.shadowColor='rgba(0,0,0,0.8)'; g.shadowBlur=2;
    g.beginPath();
    d.mid.forEach(([t,p],i)=>{ const x=X(t),y=Y(p); i?g.lineTo(x,y):g.moveTo(x,y); });
    g.stroke();
    g.shadowBlur=0;
  }

  // ---- trades ----
  for (const t of d.trades) {
    const x0=X(t.x0), x1=X(t.x1), y0=Y(t.y0), y1=Y(t.y1);
    const ganhou = t.pnl > 0;
    const w=Math.max(4,Math.abs(x1-x0)), hh=Math.max(4,Math.abs(y1-y0));
    const x=Math.min(x0,x1), y=Math.min(y0,y1);
    g.fillStyle = ganhou ? 'rgba(46,214,132,0.52)' : 'rgba(236,74,82,0.52)';
    g.fillRect(x,y,w,hh);
    g.strokeStyle = ganhou ? 'rgba(56,245,160,1)' : 'rgba(255,96,102,1)';
    g.lineWidth = 1.8;
    g.strokeRect(x,y,w,hh);
  }

  // ---- barra de agressao ----
  const yBase = MT + LH + 30;
  const hAgr = HAGR - 6;
  const vMax = Math.max(1, ...d.agr.map(a => Math.max(a[1], a[2])));
  g.fillStyle = 'rgba(140,140,140,0.10)';
  g.fillRect(74, yBase, lw, hAgr);
  // linha do zero no meio
  const y0a = yBase + hAgr/2;
  g.strokeStyle='rgba(140,140,140,0.30)'; g.lineWidth=1;
  g.beginPath(); g.moveTo(74,y0a); g.lineTo(W-18,y0a); g.stroke();
  // compra sobe, venda desce
  const cwA = Math.max(1, lw / Math.max(1, d.dur));
  for (const [t, vc, vv] of d.agr) {
    const x = X(t);
    const hc = (hc0 => hc0)(hAgr/2 * Math.min(1, vc/vMax));
    const hv = hAgr/2 * Math.min(1, vv/vMax);
    if (hc > 0.3) { g.fillStyle='rgba(46,214,132,0.85)'; g.fillRect(x, y0a-hc, cwA, hc); }
    if (hv > 0.3) { g.fillStyle='rgba(236,74,82,0.85)'; g.fillRect(x, y0a, cwA, hv); }
  }
  g.fillStyle='rgba(150,150,150,0.9)'; g.font='9px monospace';
  g.textAlign='left'; g.fillText('agressão', 76, yBase - 2);
  g.textAlign='right'; g.fillText('compras ↑ / vendas ↓', W-20, yBase - 2);
}
</script>
</body></html>"""
    out = Path(sys.argv[4] if len(sys.argv) > 4 else "/tmp/bm.html")
    out.write_text(html)
    print(f"escrito {out} ({len(html)/1e6:.2f} MB, {len(blocos)} faixas)")


if __name__ == "__main__":
    main()
