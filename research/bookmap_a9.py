"""Bookmap de verdade: heatmap de liquidez + trades como retangulos.

O QUE MUDA EM RELACAO AO ANTERIOR
    Os dois graficos que fiz antes estavam errados por motivos diferentes:

    1) o de "bookmap": agregava por MINUTO. Um minuto inteiro virava uma linha
       de cor. Nao mostrava parede de liquidez nem para onde o preco ia.
    2) o de candles: mostrava o preco bem, mas nao mostrava o BOOK — e o
       pedido era ver a operacao DENTRO do book.

    Aqui cada celula e (segundo, nivel de preco). E o mesmo dado que o app
    desenha ao vivo: 1 linha por (timestamp, preco, lado). O bin e 1 s x 2,5
    pts (meio tick do WIN) e o valor e o VOLUME MAXIMO do nivel no segundo —
    maximo, nao soma: uma parede de 600 contratos parada por 40 s deve continuar
    parecendo parede, nao ser esmagada por 40 somas.

    O trade vira RETANGULO: x = abertura ate fechamento, y = preco de entrada
    ate preco de saida. Verde ganhou, vermelho perdeu. A area do retangulo e
    literalmente "o que a operacao ocupou do book, no tempo e no preco".

POR QUE CANVAS E NAO SVG
    271 mil retangulos em SVG = ~40 MB de DOM; o navegador engasga. Canvas
    desenha o mesmo em ~200 ms e o arquivo fica leve.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

W, H = 1180, 560
M_ESQ, M_DIR, M_TOPO, M_BASE = 70, 16, 34, 44

VERDE = (34, 160, 100)
VERMELHO = (210, 72, 78)


def s2(iso):
    return int(iso[11:13]) * 3600 + int(iso[14:16]) * 60 + int(iso[17:19])


def s2_de_epoch(valor):
    """Epoch -> segundo do dia no fuso do dado (-03).

    O Postgres devolve `to_timestamp(...)` em epoch; o resto do grafico usa
    segundo-do-dia. Converter AQUI, uma vez, e o que garante que celula, trade
    e mid falem a mesma lingua.
    """
    dt = datetime.fromtimestamp(float(valor))
    return dt.hour * 3600 + dt.minute * 60 + dt.second


def monta(dia, cells, trades_dia, mids):
    """Um canvas por FAIXA de 30 min, como o Bookmap faz.

    POR QUE FAIXAS E NAO O DIA INTEIRO
        Medido: o dia 16/11 tem 24.058 s e 3.485 pts de range. Em 1094x482 px,
        cada segundo vale 0,045 px e cada nivel de 5 pts vale 0,69 px. Resultado:
        2.087 blocos desenhados com 4,7% de cobertura — o heatmap existe e nao
        se ve. Nenhum ajuste de opacidade resolve isso: e resolucao.
        Numa faixa de 30 min, 1 s vira 0,6 px e o nivel vira 3-4 px: a parede
        aparece. E assim que o Bookmap de verdade faz — ele rola no tempo.
    """
    if not cells:
        return ""
    cells = [[s2_de_epoch(c[0]), c[1], c[2], c[3]] for c in cells]
    t_ini = int(min(c[0] for c in cells))
    t_fim = int(max(c[0] for c in cells))
    p_lo = min(c[1] for c in cells)
    p_hi = max(c[1] for c in cells)
    if p_hi <= p_lo:
        p_hi = p_lo + 1

    FAIXA = 1800          # 30 min
    blocos = []
    ini = t_ini
    while ini < t_fim:
        fim = ini + FAIXA
        sub = [c for c in cells if ini <= c[0] < fim]
        if not sub:
            ini = fim
            continue

        # escala do PAINEL: preco da faixa, nao do dia (senao volta o mesmo
        # problema — 8 h de range em 30 min de dados)
        pl = min(c[1] for c in sub)
        ph = max(c[1] for c in sub)
        if ph - pl < 40:                     # faixa parada: da um minimo de zoom
            meio = (pl + ph) / 2
            pl, ph = meio - 20, meio + 20
        else:
            pad = (ph - pl) * 0.08
            pl, ph = pl - pad, ph + pad

        vmax = max(c[3] for c in sub) or 1
        dados = [[c[0] - ini, round(c[1] - pl, 1), 1 if str(c[2]) == "1" else 0,
                  int(round(100 * c[3] / vmax))] for c in sub]

        tr = []
        for t_ in trades_dia:
            if not t_.get("ts_entrada") or not t_.get("ts_saida"):
                continue
            x0, x1 = s2(t_["ts_entrada"]), s2(t_["ts_saida"])
            if x1 < ini or x0 > fim:
                continue
            tr.append({"x0": max(x0, ini) - ini, "x1": min(x1, fim) - ini,
                       "y0": round(t_["entrada"] - pl, 1),
                       "y1": round(t_["saida"] - pl, 1),
                       "pnl": round(t_["pontos_liquidos"], 1),
                       "motivo": t_["motivo"].split(":")[-1]})
        if not tr and len(sub) < 200:
            ini = fim
            continue

        mid_f = [[s2(str(m[0])) - ini, float(m[1]) - pl]
                 for m in mids if ini <= s2(str(m[0])) < fim]

        tot = sum(x["pnl"] for x in tr)
        hh_i, mm_i = ini // 3600, ini % 3600 // 60
        hh_f, mm_f = fim // 3600, fim % 3600 // 60
        payload = {"dur": FAIXA, "pLo": pl, "pHi": ph, "cells": dados,
                   "trades": tr, "mid": mid_f}

        classe = "bom" if tot > 0 else ("ruim" if tot < 0 else "")
        blocos.append(f"""<div class="fx">
  <div class="cab">{hh_i:02d}:{mm_i:02d}–{hh_f:02d}:{mm_f:02d}
    <span class="sub">{len(tr)} trades · <b class="{classe}">{tot:+.0f} pts</b></span></div>
  <canvas class="bm" width="{W}" height="{H}" data-bm='{json.dumps(payload)}'></canvas>
</div>""")
        ini = fim

    tot_dia = sum(t_["pontos_liquidos"] for t_ in trades_dia)
    acertos = sum(1 for t_ in trades_dia if t_["pontos_liquidos"] > 0)
    return f"""<h3>{dia} <span class="sub">{len(trades_dia)} trades · {tot_dia:+.0f} pts ·
acerto {100*acertos/max(1,len(trades_dia)):.0f}%</span></h3>
{''.join(blocos)}"""


def main():
    dia = sys.argv[1]
    cells = json.loads(Path(sys.argv[2]).read_text())
    trades_todos = json.loads(Path("/tmp/a9h2.json").read_text())["trades"]
    mids_arq = Path(sys.argv[3])
    mids = json.loads(mids_arq.read_text())

    trades_dia = [t for t in trades_todos if t["sessao_id"] == dia]
    partes = [monta(dia, cells, trades_dia, mids)]

    html = """<!doctype html><html><head><meta charset="utf-8"><style>
body{margin:0;font-family:var(--font,ui-sans-serif);color:var(--foreground);background:transparent}
h3{font-size:13px;font-family:monospace;margin:6px 0}
.sub{color:var(--muted-foreground);font-size:11px;font-weight:400}
.bom{color:#2fbf71}.ruim{color:#e5484d}
.fx{margin-bottom:6px}
.cab{font-size:10.5px;font-family:monospace;color:var(--muted-foreground);margin:0 0 2px}
canvas{width:100%;height:auto;display:block;border:1px solid var(--border);border-radius:3px}
.leg{font-size:10.5px;color:var(--muted-foreground);font-family:monospace;margin:0 0 8px}
</style></head><body>
<p class="leg">bookmap WIN · faixas de 30 min · fundo = liquidez (verde bid / vermelho ask, opacidade = volume)
· retângulo = operação (x abertura→fechamento, y entrada→saída)</p>
""" + "".join(partes) + """
<script>
for (const cv of document.querySelectorAll('canvas.bm')) {
  const d = JSON.parse(cv.dataset.bm);
  const g = cv.getContext('2d');
  const W = cv.width, H = cv.height;
  const ML=62, MR=12, MT=10, MB=26;
  const lw = W-ML-MR, lh = H-MT-MB;
  const X = t => ML + lw * Math.min(1, Math.max(0, t / d.dur));
  const Y = p => MT + lh * (1 - Math.min(1, Math.max(0, p / (d.pHi - d.pLo))));

  // ---- heatmap: acumula MAX por bloco de 3x2 px ----
  const BX = 3, BY = 2;
  const acc = new Map();
  for (const [t,p,lado,v] of d.cells) {
    const x = Math.floor(X(t)/BX)*BX, y = Math.floor(Y(p)/BY)*BY;
    if (x < ML || x >= W-MR || y < MT || y >= H-MB) continue;
    const k = x+','+y;
    let c = acc.get(k); if (!c) { c = {b:0,a:0}; acc.set(k,c); }
    if (lado===0) { if (v>c.b) c.b=v; } else { if (v>c.a) c.a=v; }
  }
  for (const [k,o] of acc) {
    const [x,y] = k.split(',').map(Number);
    const m = Math.max(o.b,o.a);
    const a = 0.16 + 0.80 * Math.pow(m/100, 0.40);
    g.fillStyle = o.a > o.b ? 'rgba(214,64,70,'+a.toFixed(3)+')'
                            : 'rgba(28,158,92,'+a.toFixed(3)+')';
    g.fillRect(x,y,BX,BY);
  }

  // grade
  g.strokeStyle='rgba(128,128,128,0.20)'; g.lineWidth=1;
  g.fillStyle='rgba(128,128,128,0.95)'; g.font='9px monospace';
  for (let k=0;k<=4;k++){
    const pr=(d.pHi-d.pLo)*k/4, y=Y(pr);
    g.beginPath(); g.moveTo(ML,y); g.lineTo(W-MR,y); g.stroke();
    g.textAlign='right'; g.fillText(Math.round(d.pLo+pr), ML-5, y+3);
  }
  for (let k=0;k<=5;k++){
    const t=d.dur*k/5, x=X(t);
    g.textAlign='center';
    const mm=String(Math.floor(t/60)).padStart(2,'0'), ss=String(Math.floor(t%60)).padStart(2,'0');
    g.fillText('+'+mm+':'+ss, x, H-MB+14);
  }

  // mid
  if (d.mid.length > 1) {
    g.strokeStyle='rgba(250,250,250,0.92)'; g.lineWidth=1.2;
    g.beginPath();
    d.mid.forEach(([t,p],i)=>{ const x=X(t),y=Y(p); i?g.lineTo(x,y):g.moveTo(x,y); });
    g.stroke();
  }

  // TRADES: retangulos
  for (const t of d.trades) {
    const x0=X(t.x0), x1=X(t.x1), y0=Y(t.y0), y1=Y(t.y1);
    const ganhou = t.pnl > 0;
    const w=Math.max(3,Math.abs(x1-x0)), hh=Math.max(3,Math.abs(y1-y0));
    const x=Math.min(x0,x1), y=Math.min(y0,y1);
    g.fillStyle = ganhou ? 'rgba(40,200,126,0.50)' : 'rgba(230,72,80,0.50)';
    g.fillRect(x,y,w,hh);
    g.strokeStyle = ganhou ? 'rgba(50,235,150,1)' : 'rgba(255,92,98,1)';
    g.lineWidth = 1.6;
    g.strokeRect(x,y,w,hh);
  }
}
</script>
</body></html>"""
    out = Path(sys.argv[4] if len(sys.argv) > 4 else "/tmp/bookmap.html")
    out.write_text(html)
    print(f"escrito {out} ({len(html)/1e6:.2f} MB, {html.count('<canvas')} faixas)")


if __name__ == "__main__":
    main()
