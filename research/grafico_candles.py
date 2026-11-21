"""Gráfico de candles do WIN com os trades do A9 marcados por dentro.

O QUE ESTAVA ERRADO NO GRAFICO ANTERIOR (e por que este existe)
    O anterior desenhava 1 ponto por MINUTO (718 pontos em 6h40) e um
    retangulo de heatmap por minuto. Com range de 3.415 pts em 324 px de
    altura, cada pixel valia 10,5 pts — um stop de 75 pts ocupava 7 px. O
    trade inteiro era menor que a bolinha que o marcava. Isso nao e bookmap:
    e grafico de densidade horaria disfarcado.

    Aqui: candles OHLC de 1 minuto, eixo Y com zoom no trecho do dia, e cada
    trade marcado com a barra de ENTRADA e a de SAIDA encontráveis pelo eixo X.

DECISOES DE DESENHO
    - Candle de 1 min, nao heatmap: o operador quer ver onde ENTROU, e entrada
      acontece dentro da barra. Densidade de liquidez por minuto nao responde
      isso.
    - Zoom por faixa: em vez de um painel do dia inteiro, um painel por
      JANELA de 90 min em volta dos trades. No dia inteiro o candle tem 2 px
      de largura e o padrao some.
    - A entrada e a SAIDA levam cor do resultado; a linha liga as duas barras.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

W = 1080
ALTURA_CANDLE = 300
ALTURA_TOTAL = ALTURA_CANDLE + 46
M_ESQ, M_DIR, M_TOPO, M_BASE = 66, 14, 26, 42


def carrega_candles(caminho):
    """[[iso, open, high, low, close, n], ...] -> lista de dicts"""
    out = []
    for iso, o, h, l, c, n in json.loads(Path(caminho).read_text()):
        dt = datetime.fromisoformat(iso)
        out.append({
            "t": dt.strftime("%H:%M"),
            "min": dt.hour * 60 + dt.minute,
            "o": float(o), "h": float(h), "l": float(l), "c": float(c),
        })
    return out


def seg(hhmm):
    h, m = hhmm.split(":")
    return int(h) * 60 + int(m)


def painel(candles, trades, titulo, sub):
    if not candles:
        return ""
    lo = min(c["l"] for c in candles)
    hi = max(c["h"] for c in candles)
    if hi == lo:
        hi = lo + 1
    pad = (hi - lo) * 0.04
    lo -= pad
    hi += pad

    n = len(candles)
    largura_util = W - M_ESQ - M_DIR
    passo = largura_util / max(1, n)
    larg_c = max(1.0, passo * 0.62)

    def X(i):
        return M_ESQ + passo * (i + 0.5)

    def Y(p):
        return M_TOPO + (ALTURA_CANDLE) * (1 - (p - lo) / (hi - lo))

    out = []
    # grade
    for k in range(5):
        p = lo + (hi - lo) * k / 4
        y = Y(p)
        out.append(f'<line x1="{M_ESQ}" y1="{y:.1f}" x2="{W-M_DIR}" y2="{y:.1f}" '
                   f'stroke="var(--border)" stroke-width="0.5" opacity="0.5"/>')
        out.append(f'<text x="{M_ESQ-6}" y="{y+3:.1f}" fill="var(--muted-foreground)" '
                   f'font-size="9" font-family="monospace" text-anchor="end">{p:.0f}</text>')

    # candles
    for i, c in enumerate(candles):
        x = X(i)
        alta = c["c"] >= c["o"]
        cor = "#2fbf71" if alta else "#e5484d"
        out.append(f'<line x1="{x:.1f}" y1="{Y(c["h"]):.1f}" x2="{x:.1f}" y2="{Y(c["l"]):.1f}" '
                   f'stroke="{cor}" stroke-width="1"/>')
        y1, y2 = Y(max(c["o"], c["c"])), Y(min(c["o"], c["c"]))
        alt = max(1.0, y2 - y1)
        out.append(f'<rect x="{x-larg_c/2:.1f}" y="{y1:.1f}" width="{larg_c:.1f}" '
                   f'height="{alt:.1f}" fill="{cor}"/>')

    # trades: marca entrada e saida nas barras certas
    por_min = {c["min"]: i for i, c in enumerate(candles)}
    for t in trades:
        i_e, i_s = por_min.get(t["_me"]), por_min.get(t["_ms"])
        if i_e is None or i_s is None:
            continue
        cor = "#2fbf71" if t["pontos_liquidos"] > 0 else "#e5484d"
        xe, ye = X(i_e), Y(t["entrada"])
        xs, ys = X(i_s), Y(t["saida"])
        out.append(f'<line x1="{xe:.1f}" y1="{ye:.1f}" x2="{xs:.1f}" y2="{ys:.1f}" '
                   f'stroke="{cor}" stroke-width="1.3" opacity="0.85" stroke-dasharray="3 2"/>')
        # entrada: seta para dentro do candle
        dirx = 1 if t["direcao"] > 0 else -1
        tri = (f'{xe:.1f},{ye-dirx*8:.1f} {xe-4.5:.1f},{ye-dirx*1:.1f} {xe+4.5:.1f},{ye-dirx*1:.1f}')
        out.append(f'<polygon points="{tri}" fill="{cor}"/>')
        out.append(f'<circle cx="{xs:.1f}" cy="{ys:.1f}" r="2.6" fill="none" '
                   f'stroke="{cor}" stroke-width="1.6"/>')

    # eixo x
    marca_cada = max(1, n // 12)
    for i in range(0, n, marca_cada):
        out.append(f'<text x="{X(i):.1f}" y="{ALTURA_CANDLE+M_TOPO+15}" fill="var(--muted-foreground)" '
                   f'font-size="9" font-family="monospace" text-anchor="middle">{candles[i]["t"]}</text>')

    out.append(f'<text x="{M_ESQ}" y="16" fill="var(--foreground)" font-size="12" '
               f'font-family="monospace" font-weight="700">{titulo}</text>')
    out.append(f'<text x="{M_ESQ+150}" y="16" fill="var(--muted-foreground)" font-size="10" '
               f'font-family="monospace">{sub}</text>')

    return (f'<svg viewBox="0 0 {W} {ALTURA_TOTAL}" '
            f'style="width:100%;height:auto;display:block">' + "".join(out) + "</svg>")


def main():
    candles = carrega_candles(sys.argv[1])
    dados = json.loads(Path(sys.argv[2]).read_text())
    dia = sys.argv[3]

    trades = [t for t in dados["trades"] if t["sessao_id"] == dia]

    # casa marcas de tempo (entrada e saida) por ordem, como em mede_a9_relogio
    marcas = [(m[0][:10], seg(m[0][11:16])) for m in dados.get("marcas", [])]
    mi = 0
    for t in trades:
        while mi < len(marcas):
            d, s = marcas[mi]
            if d == dia:
                t["_me"] = s
                mi += 1
                break
            mi += 1
    for t in trades:
        if "_me" not in t:
            continue
        fut = [s for (d, s) in marcas if d == dia and s >= t["_me"]]
        t["_ms"] = fut[1] if len(fut) > 1 else t["_me"]

    # paineis por janela de 90 min em volta do primeiro trade de cada bloco
    blocos, i = [], 0
    while i < len(trades):
        ini = trades[i]["_me"] - 5
        fim = ini + 90
        do_bloco = [t for t in trades[i:] if t.get("_me") is not None and t["_me"] <= fim]
        janela = [c for c in candles if ini <= c["min"] <= fim]
        if janela:
            tot = sum(t["pontos_liquidos"] for t in do_bloco)
            blocos.append(painel(
                janela, do_bloco,
                f"{dia} · {ini//60:02d}:{ini%60:02d}–{fim//60:02d}:{fim%60:02d}",
                f"{len(do_bloco)} trades · {tot:+.0f} pts"))
        i += max(1, len(do_bloco))

    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;font-family:var(--font,ui-sans-serif);color:var(--foreground);background:transparent}}
.wrap{{display:flex;flex-direction:column;gap:10px}}
.leg{{font-size:10.5px;color:var(--muted-foreground);font-family:monospace}}
</style></head><body><div class="wrap">
<p class="leg">candles de 1 min do mid · ▲ entrada (cor = resultado) · ○ saída · tracejado liga as duas</p>
{''.join(blocos)}
</div></body></html>"""
    out = Path(sys.argv[4] if len(sys.argv) > 4 else "/tmp/candles.html")
    out.write_text(html)
    print(f"escrito {out} ({len(html)} bytes, {len(blocos)} paineis)")


if __name__ == "__main__":
    main()
