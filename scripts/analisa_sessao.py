#!/usr/bin/env python3
"""Relatório da sessão: preço × book × agressão × trades, num HTML só (sem servidor).

LÊ SÓ. Não grava no banco, não fala com o core. Sai tudo do arquivo morto.

DE ONDE VEM CADA COISA
    preço/mid     `book`      (snapshots crus; média do mid por segundo)
    book por lado `book_seg`  (agregado de 1 s: mid, vol_bid, vol_ask)
    agressão      `tick`      (volume por lado usando `lado_inferido` — a MESMA
                               inferência do core: last>=ask compra, last<=bid venda)
    trades        `trade`     (round trip: entrada, saída, bruto, líquido, motivo)

POR QUE HTML E NÃO PNG
    O stdout esquece o detalhe. No HTML dá para passar o mouse e ler cada
    scheduled: preço, volume dos dois lados, agressão daquele segundo e o
    trade aberto naquele instante.

USO
    python scripts/analisa_sessao.py                      # o dia de hoje
    DATABASE_URL=postgresql://... python scripts/analisa_sessao.py --dia 2026-11-19
    ... --saida /tmp/sessao.html

Dependência: psycopg2 (já no .venv do repositório).
"""
from __future__ import annotations

import argparse
import html
import json
import os
import sys
from datetime import date

try:
    import psycopg2
except ImportError:  # pragma: no cover
    sys.exit("psycopg2 não instalado (use o .venv do repositório)")
import psycopg2.extras


def _dsn_do_ambiente() -> str:
    return (os.getenv("WBL_SESSAO_DSN") or os.getenv("DATABASE_URL")
            or os.getenv("DSN") or "")


def carrega(dsn: str, dia: date, simbolo: str) -> dict:
    with psycopg2.connect(dsn) as conn:
        cur = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)

        # 1) mid + volume dos dois lados, por segundo (agregado pronto)
        cur.execute("""
            SELECT ts, mid, vol_bid, vol_ask
              FROM book_seg
             WHERE symbol = %s AND ts >= %s::date AND ts < %s::date + interval '1 day'
             ORDER BY ts
        """, (simbolo, dia, dia))
        seg = [{"t": r["ts"].timestamp(), "mid": float(r["mid"]),
                "vb": float(r["vol_bid"] or 0), "va": float(r["vol_ask"] or 0)}
               for r in cur.fetchall()]

        # 2) agressão por segundo, da FITA: volume por lado inferido
        cur.execute("""
            SELECT date_trunc('second', ts) AS s,
                   sum(CASE WHEN lado_inferido = 1 THEN volume ELSE 0 END) AS compra,
                   sum(CASE WHEN lado_inferido = -1 THEN volume ELSE 0 END) AS venda,
                   count(*) AS n
              FROM tick
             WHERE symbol = %s AND ts >= %s::date AND ts < %s::date + interval '1 day'
             GROUP BY 1 ORDER BY 1
        """, (simbolo, dia, dia))
        agr = {r["s"].timestamp(): {"c": float(r["compra"] or 0),
                                    "v": float(r["venda"] or 0),
                                    "n": int(r["n"])}
               for r in cur.fetchall()}

        # 3) trades do dia
        cur.execute("""
            SELECT aberto_em, fechado_em, modo, direcao, entrada, saida,
                   bruto, liq, motivo, duracao_s
              FROM trade
             WHERE symbol = %s AND aberto_em::date = %s
             ORDER BY aberto_em
        """, (simbolo, dia, dia))
        trades = [{"abre": r["aberto_em"].timestamp(),
                   "fecha": (r["fechado_em"] or r["aberto_em"]).timestamp(),
                   "modo": r["modo"], "dir": int(r["direcao"]),
                   "entrada": float(r["entrada"]), "saida": float(r["saida"] or 0),
                   "bruto": float(r["bruto"] or 0), "liq": float(r["liq"] or 0),
                   "motivo": r["motivo"] or "", "dur": float(r["duracao_s"] or 0)}
                  for r in cur.fetchall()]

    for s in seg:
        a = agr.get(s["t"], {"c": 0, "v": 0, "n": 0})
        s.update(compra=a["c"], venda=a["v"], n_ticks=a["n"])
    return {"seg": seg, "trades": trades, "dia": str(dia), "simbolo": simbolo}


def resumo(d: dict) -> dict:
    seg, trades = d["seg"], d["trades"]
    if not seg:
        return {"vazio": True}
    mids = [s["mid"] for s in seg]
    liq = [t["liq"] for t in trades]
    acertos = [x for x in liq if x > 0]
    return {
        "vazio": False,
        "n_seg": len(seg),
        "min": min(mids), "max": max(mids),
        "amplitude": max(mids) - min(mids),
        "abertura": seg[0]["mid"], "fechamento": seg[-1]["mid"],
        "n_trades": len(trades),
        "total": round(sum(liq), 1),
        "acerto": round(100 * len(acertos) / len(liq), 1) if liq else 0.0,
        "alvos": sum(1 for t in trades if t["motivo"] == "alvo"),
        "stops": sum(1 for t in trades if t["motivo"] == "stop"),
        "dur_media": round(sum(t["dur"] for t in trades) / len(trades)) if trades else 0,
        "vol_negociado": round(sum(s["compra"] + s["venda"] for s in seg)),
    }


def _html(d: dict, r: dict) -> str:
    dados = json.dumps({"seg": d["seg"], "trades": d["trades"], "resumo": r})
    cartao = lambda rot, val, sub="": (
        f'<div class="k"><span>{html.escape(rot)}</span>'
        f'<b>{html.escape(str(val))}</b><i>{html.escape(sub)}</i></div>')
    cor_total = "#3fb950" if r.get("total", 0) >= 0 else "#f85149"
    return f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8">
<title>WIN Book Lab — sessão {d['dia']}</title>
<style>
 body{{background:#0d1117;color:#c9d1d9;font:13px system-ui,sans-serif;margin:0;padding:16px}}
 h1{{font-size:16px;margin:0 0 4px}} .sub{{color:#8b949e;font-size:12px;margin-bottom:14px}}
 .cards{{display:flex;gap:10px;flex-wrap:wrap;margin-bottom:14px}}
 .k{{background:#161b22;border:1px solid #30363d;border-radius:8px;padding:8px 12px;min-width:96px}}
 .k span{{display:block;color:#8b949e;font-size:10px;text-transform:uppercase}}
 .k b{{font-size:16px;font-family:ui-monospace,monospace}} .k i{{font-size:10px;color:#8b949e;font-style:normal}}
 canvas{{width:100%;background:#0d1117;border:1px solid #30363d;border-radius:8px;display:block;margin-bottom:10px}}
 #tip{{position:fixed;pointer-events:none;background:#1c2333;border:1px solid #4f8cff;
   border-radius:6px;padding:6px 8px;font:11px ui-monospace,monospace;display:none;z-index:9}}
 table{{border-collapse:collapse;font:11px ui-monospace,monospace;width:100%}}
 th,td{{padding:4px 8px;border-bottom:1px solid #21262d;text-align:right}}
 th{{color:#8b949e;text-align:right}} td.c{{text-align:center}}
 .pos{{color:#3fb950}} .neg{{color:#f85149}}
</style></head><body>
<h1>WIN Book Lab — {d['simbolo']} · sessão {d['dia']}</h1>
<div class="sub">preço × book por lado × agressão × trades · gerado de <code>{html.escape(d.get('fonte', ''))}</code></div>
<div class="cards">
 {cartao('abertura', r.get('abertura'))}{cartao('fechamento', r.get('fechamento'))}
 {cartao('mín / máx', f"{r.get('min')} / {r.get('max')}")}{cartao('amplitude', r.get('amplitude'), 'pts')}
 {cartao('trades', r.get('n_trades'), f"{r.get('alvos')} alvo · {r.get('stops')} stop")}
 <div class="k"><span>resultado líq.</span><b style="color:{cor_total}">{r.get('total')}</b><i>pts · {r.get('acerto')}% acerto</i></div>
 {cartao('vol. negociado', r.get('vol_negociado'), 'contratos (fita)')}
 {cartao('amostras', r.get('n_seg'), 'segundos de book')}
</div>
<canvas id="preco" height="300"></canvas>
<canvas id="book" height="170"></canvas>
<canvas id="agressao" height="150"></canvas>
<div id="tip"></div>
<table id="tabela"><thead><tr><th>abriu</th><th>dir.</th><th>entrada</th><th>saída</th><th>bruto</th>
<th>líquido</th><th>motivo</th><th>dur</th></tr></thead><tbody></tbody></table>
<script>
const D = {dados};
const CV = {{p: document.getElementById('preco'), b: document.getElementById('book'), a: document.getElementById('agressao')}};
const tip = document.getElementById('tip');
let geometria = null;
function tempo(t){{ return new Date(t*1000).toLocaleTimeString('pt-BR',{{hour12:false}}); }}
function escala(cv){{
  const dpr = window.devicePixelRatio || 1;
  cv.width = cv.clientWidth * dpr; cv.height = cv.clientHeight * dpr;
  const ctx = cv.getContext('2d'); ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,cv.clientWidth,cv.clientHeight);
  return {{ctx, W: cv.clientWidth, H: cv.clientHeight}};
}}
function desenha(){{
  const seg = D.seg; if (!seg.length) return;
  const t0 = seg[0].t, t1 = seg[seg.length-1].t;
  const mid = seg.map(s=>s.mid);
  const lo = Math.min(...mid) - 20, hi = Math.max(...mid) + 20;
  const x = t => 56 + (t - t0) / Math.max(1, t1 - t0) * (CV.p.clientWidth - 70);

  // ---- preço + zonas dos trades
  let g = escala(CV.p);
  const y = v => 12 + (hi - v) / (hi - lo) * (g.H - 34);
  g.ctx.strokeStyle = '#21262d'; g.ctx.fillStyle = '#8b949e'; g.ctx.font = '10px monospace';
  for (let k = 0; k <= 4; k++) {{
    const v = lo + (hi-lo) * k/4, yy = Math.round(y(v)) + 0.5;
    g.ctx.beginPath(); g.ctx.moveTo(56, yy); g.ctx.lineTo(g.W-10, yy); g.ctx.stroke();
    g.ctx.fillText(Math.round(v), 6, yy+3);
  }}
  g.ctx.strokeStyle = '#4f8cff'; g.ctx.lineWidth = 1.4; g.ctx.beginPath();
  seg.forEach((s,i)=>{{ i ? g.ctx.lineTo(x(s.t), y(s.mid)) : g.ctx.moveTo(x(s.t), y(s.mid)); }});
  g.ctx.stroke();
  // trades: faixa da posição + seta de entrada/saída
  D.trades.forEach(t => {{
    const xa = x(t.abre), xf = x(t.fecha), ya = y(t.entrada), yf = y(t.saida);
    const ok = t.liq >= 0;
    g.ctx.fillStyle = ok ? 'rgba(63,185,80,.14)' : 'rgba(248,81,73,.14)';
    g.ctx.fillRect(xa, Math.min(ya,yf), Math.max(2, xf-xa), Math.abs(yf-ya) + 2);
    g.ctx.strokeStyle = ok ? '#3fb950' : '#f85149'; g.ctx.lineWidth = 1.5;
    g.ctx.beginPath(); g.ctx.moveTo(xa, ya); g.ctx.lineTo(xf, yf); g.ctx.stroke();
    g.ctx.fillStyle = ok ? '#3fb950' : '#f85149';
    g.ctx.beginPath(); g.ctx.arc(xa, ya, 3, 0, 7); g.ctx.fill();
    g.ctx.fillStyle = '#8b949e'; g.ctx.font = '9px monospace';
    g.ctx.fillText((t.liq>0?'+':'') + t.liq.toFixed(1), xa+3, ya - 4 + (t.dir>0?-8:8));
  }});

  // ---- book: volume parado por lado (verde bid / vermelho ask)
  g = escala(CV.b);
  const maxB = Math.max(1, ...seg.map(s=>Math.max(s.vb, s.va)));
  const meio = g.H/2;
  seg.forEach(s => {{
    const xx = x(s.t), hb = (s.vb/maxB) * (meio-8), ha = (s.va/maxB) * (meio-8);
    g.ctx.fillStyle = 'rgba(47,191,113,.65)'; g.ctx.fillRect(xx, meio-hb, 1.6, hb);
    g.ctx.fillStyle = 'rgba(229,72,77,.65)'; g.ctx.fillRect(xx, meio, 1.6, ha);
  }});
  g.ctx.fillStyle = '#8b949e'; g.ctx.font = '10px monospace';
  g.ctx.fillText('book: vol. parado bid ↑ / ask ↓  (máx '+Math.round(maxB)+')', 60, 12);

  // ---- agressão: volume negociado por lado — a mais alta na base
  g = escala(CV.a);
  const maxA = Math.max(1, ...seg.map(s=>Math.max(s.compra, s.venda)));
  seg.forEach(s => {{
    const xx = x(s.t), hc = (s.compra/maxA) * (g.H-22), hv = (s.venda/maxA) * (g.H-22);
    g.ctx.fillStyle = 'rgba(63,185,80,.85)'; g.ctx.fillRect(xx, g.H-hc-14, 1.6, hc);
    g.ctx.fillStyle = 'rgba(248,81,73,.85)'; g.ctx.fillRect(xx+1.6, g.H-hv-14, 1.6, hv);
  }});
  g.ctx.fillStyle = '#8b949e'; g.ctx.fillText('agressão: vol. da fita — compra (verde, base) / venda (vermelho)', 60, 12);

  geometria = {{t0, t1, x: x, seg, W: CV.p.clientWidth}};
}}

CV.p.addEventListener('mousemove', e => {{
  if (!geometria) return;
  const r = CV.p.getBoundingClientRect(), mx = e.clientX - r.left;
  const t = geometria.t0 + (mx - 56) / Math.max(1, geometria.W - 70) * (geometria.t1 - geometria.t0);
  let best = null, bd = 1e9;
  for (const s of geometria.seg) {{ const d = Math.abs(s.t - t); if (d < bd) {{ bd = d; best = s; }} }}
  if (!best || bd > 30) {{ tip.style.display = 'none'; return; }}
  const dentro = D.trades.find(t => t.abre <= best.t && best.t <= t.fecha);
  tip.innerHTML = tempo(best.t)
    + '<br>mid ' + best.mid.toFixed(1)
    + '<br>book bid ' + Math.round(best.vb) + ' / ask ' + Math.round(best.va)
    + '<br>agressão ' + Math.round(best.compra) + ' compra / ' + Math.round(best.venda) + ' venda (' + best.n_ticks + ' negócios)'
    + (dentro ? '<br><b>posição: ' + (dentro.dir>0?'COMPRA':'VENDA') + ' ' + dentro.entrada + ' → alvo/stop em jogo</b>' : '');
  tip.style.display = 'block'; tip.style.left = (e.clientX + 14) + 'px'; tip.style.top = (e.clientY + 10) + 'px';
}});
CV.p.addEventListener('mouseleave', () => tip.style.display = 'none');
new ResizeObserver(desenha).observe(CV.p);
desenha();

const tb = document.querySelector('#tabela tbody');
D.trades.forEach(t => {{
  const tr = document.createElement('tr');
  const cls = t.liq >= 0 ? 'pos' : 'neg';
  tr.innerHTML = `<td class="c">${{tempo(t.abre)}}</td><td class="c">${{t.dir>0?'compra':'venda'}}</td>`
    + `<td>${{t.entrada}}</td><td>${{t.saida}}</td><td>${{t.bruto>0?'+':''}}${{t.bruto}}</td>`
    + `<td class="${{cls}}">${{t.liq>0?'+':''}}${{t.liq}}</td><td class="c">${{t.motivo}}</td><td class="c">${{Math.round(t.dur)}} s</td>`;
  tb.appendChild(tr);
}});
</script></body></html>"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dia", default=str(date.today()))
    ap.add_argument("--simbolo", default=os.getenv("WBL_SIMBOLO", "WINZ26"))
    ap.add_argument("--saida", default=None)
    ap.add_argument("--dsn", default=None)
    a = ap.parse_args()
    dsn = a.dsn or _dsn_do_ambiente()
    if not dsn:
        sys.exit("sem DSN: passe --dsn ou defina DATABASE_URL/DSN")
    dia = date.fromisoformat(a.dia)
    d = carrega(dsn, dia, a.simbolo)
    d["fonte"] = dsn.split("@")[-1]
    r = resumo(d)
    saida = a.saida or f"/tmp/wbl-sessao-{a.dia}.html"
    if r.get("vazio"):
        print(f"sem book_seg para {a.simbolo} em {a.dia}")
        return 1
    with open(saida, "w", encoding="utf-8") as f:
        f.write(_html(d, r))
    print(json.dumps(r, indent=2, ensure_ascii=False))
    print(f"\nhtml: {saida}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
