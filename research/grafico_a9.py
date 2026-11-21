"""Gera o HTML do gráfico: bookmap (heatmap) + entradas/saidas do A9 + curva.

Lê os JSONs que `roda_a9_dia.py` produziu e desenha em SVG puro, sem
dependência: o preview do Hermes injeta o tema como variável CSS, e SVG com
`var(--foreground)` acompanha claro/escuro.

DUAS DECISÕES QUE VALEM REGISTRO
  1. TEMPO NO EIXO X, PREÇO NO Y — igual ao bookmap do app. As entradas são
     marcadas no par (hora, preço) do trade, não no índice do array: sem isso
     um trecho parado (mercado lento) apareceria esticado e um trecho movido
     apareceria comprimido, e a leitura de "onde ele entrou" seria falsa.
  2. HEATMAP AGREGADO POR MINUTO e por preço de 5 pts. O book cru tem 83 mil
     snapshots × 641 preços por dia; desenhar célula a célula dá 50 MB de SVG.
     Agregar mantém a leitura (onde estava a liquidez) com 6 mil células.
"""
import json
import sys
from pathlib import Path

W, H = 1000, 420
M_ESQ, M_DIR, M_TOPO, M_BASE = 58, 76, 30, 46


def escala(valores):
    lo, hi = min(valores), max(valores)
    if hi == lo:
        hi = lo + 1
    return lo, hi


def heat_por_dia(svg_heat, t_min, t_max, p_min, p_max):
    """Células do bookmap: x = minuto, y = preço, cor = volume."""
    cor = {
        "bid": (26, 145, 90),     # verde
        "ask": (200, 70, 75),     # vermelho
    }
    celulas = []
    for (t, preco, vol, lado) in svg_heat:
        x = M_ESQ + (W - M_ESQ - M_DIR) * (t - t_min) / max(1e-9, (t_max - t_min))
        y = M_TOPO + (H - M_TOPO - M_BASE) * (1 - (preco - p_min) / max(1e-9, (p_max - p_min)))
        celulas.append((x, y, vol, lado))
    if not celulas:
        return ""
    vmax = max(c[2] for c in celulas) or 1
    lw = max(1.0, (W - M_ESQ - M_DIR) / max(1, len({c[0] for c in celulas})))
    lh = max(1.5, (H - M_TOPO - M_BASE) / max(1, len({c[1] for c in celulas})))
    saida = []
    for x, y, vol, lado in celulas:
        a = 0.10 + 0.62 * (vol / vmax)
        r, g, b = cor[lado]
        saida.append(
            f'<rect x="{x:.1f}" y="{y:.1f}" width="{lw:.1f}" height="{lh:.1f}" '
            f'fill="rgb({r},{g},{b})" opacity="{a:.2f}"/>'
        )
    return "".join(saida)


def desenha(dia, dados, heat):
    mids = dados["mids"]
    horas = dados["horas"]
    trades = dados["trades"]

    def seg(h):
        p = h.split(":")
        return int(p[0]) * 3600 + int(p[1]) * 60 + int(p[2])

    ts = [seg(h) for h in horas]
    t_min, t_max = ts[0], ts[-1]
    p_min, p_max = escala(mids)

    def X(t):
        return M_ESQ + (W - M_ESQ - M_DIR) * (t - t_min) / max(1e-9, t_max - t_min)

    def Y(p):
        return M_TOPO + (H - M_TOPO - M_BASE) * (1 - (p - p_min) / max(1e-9, p_max - p_min))

    partes = []

    # heatmap
    if heat:
        cel = [(seg(h), pr, v, ld) for (h, pr, v, ld) in heat]
        partes.append(heat_por_dia(cel, t_min, t_max, p_min, p_max))

    # linha do mid
    passo = max(1, len(mids) // 1600)
    pts = " ".join(f"{X(ts[i]):.1f},{Y(mids[i]):.1f}" for i in range(0, len(mids), passo))
    partes.append(f'<polyline points="{pts}" fill="none" stroke="var(--foreground)" '
                  f'stroke-width="0.9" opacity="0.75"/>')

    # alvo/stop das zonas (linhas horizontais fracas)
    for lo, hi in dados.get("zonas", []):
        if p_min <= lo <= p_max:
            partes.append(f'<line x1="{M_ESQ}" y1="{Y(lo):.1f}" x2="{W-M_DIR}" y2="{Y(lo):.1f}" '
                          f'stroke="var(--accent)" stroke-width="0.6" opacity="0.25" stroke-dasharray="3 4"/>')
        if p_min <= hi <= p_max:
            partes.append(f'<line x1="{M_ESQ}" y1="{Y(hi):.1f}" x2="{W-M_DIR}" y2="{Y(hi):.1f}" '
                          f'stroke="var(--accent)" stroke-width="0.6" opacity="0.25" stroke-dasharray="3 4"/>')

    # trades: entrada (circulo) e saida (x), ligados
    acumulado = 0.0
    for t in trades:
        ti = seg(t["abre"]) if isinstance(t["abre"], str) else t["abre"]
        tf = seg(t["fecha"]) if isinstance(t["fecha"], str) else t["fecha"]
        pe, ps = t["entrada"], t["saida"]
        cor = "#2fbf71" if t["pnl"] > 0 else "#e5484d"
        partes.append(f'<line x1="{X(ti):.1f}" y1="{Y(pe):.1f}" x2="{X(tf):.1f}" y2="{Y(ps):.1f}" '
                      f'stroke="{cor}" stroke-width="1.2" opacity="0.85"/>')
        partes.append(f'<circle cx="{X(ti):.1f}" cy="{Y(pe):.1f}" r="3" fill="{cor}" opacity="0.95"/>')
        partes.append(f'<text x="{X(tf)+4:.1f}" y="{Y(ps)+3:.1f}" fill="{cor}" '
                      f'font-size="8" font-family="monospace" opacity="0.9">{int(t["pnl"]):+d}</text>')

    # eixos
    for k in range(5):
        p = p_min + (p_max - p_min) * k / 4
        y = Y(p)
        partes.append(f'<text x="{M_ESQ-6}" y="{y+3:.1f}" fill="var(--muted-foreground)" '
                      f'font-size="9" font-family="monospace" text-anchor="end">{p:.0f}</text>')
    for k in range(6):
        t = t_min + (t_max - t_min) * k / 5
        x = X(t)
        hh = int(t // 3600)
        mm = int((t % 3600) // 60)
        partes.append(f'<text x="{x:.1f}" y="{H-M_BASE+14}" fill="var(--muted-foreground)" '
                      f'font-size="9" font-family="monospace" text-anchor="middle">{hh:02d}:{mm:02d}</text>')

    total = sum(t["pnl"] for t in trades)
    acertos = sum(1 for t in trades if t["pnl"] > 0)
    rodape = (f'{len(trades)} trades · {total:+.0f} pts · acerto {100*acertos/max(1,len(trades)):.0f}%'
              f' · alvo {dados.get("alvo")} / stop {dados.get("stop")}')
    partes.append(f'<text x="{M_ESQ}" y="18" fill="var(--foreground)" font-size="11" '
                  f'font-family="monospace" font-weight="600">{dia}</text>')
    partes.append(f'<text x="{M_ESQ+90}" y="18" fill="var(--muted-foreground)" font-size="10" '
                  f'font-family="monospace">{rodape}</text>')

    return (f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block">'
            + "".join(partes) + "</svg>")


def main():
    pasta = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp")
    dias = sys.argv[2].split(",") if len(sys.argv) > 2 else ["2026-11-16", "2026-11-17", "2026-11-18"]

    blocos, curva = [], []
    acumulado = 0.0
    for dia in dias:
        arq = pasta / f"a9_{dia}.json"
        if not arq.exists():
            print(f"falta {arq}", file=sys.stderr)
            continue
        dados = json.loads(arq.read_text())
        heat_arq = pasta / f"heat_{dia}.json"
        heat = json.loads(heat_arq.read_text()) if heat_arq.exists() else []
        blocos.append(desenha(dia, dados, heat))

        # curva acumulada
        for t in dados["trades"]:
            acumulado += t["pnl"]
            curva.append((len(curva), acumulado))

    # ---- curva de resultado ----
    svg_curva = ""
    if curva:
        w2, h2 = W, 190
        ys = [c[1] for c in curva]
        lo, hi = min(0, min(ys)), max(0, max(ys))
        if hi == lo:
            hi = lo + 1
        def CX(i): return 58 + (w2 - 58 - 40) * i / max(1, len(curva) - 1)
        def CY(v): return 26 + (h2 - 26 - 30) * (1 - (v - lo) / (hi - lo))
        pts = " ".join(f"{CX(i):.1f},{CY(v):.1f}" for i, v in curva)
        zero = CY(0)
        svg_curva = (
            f'<svg viewBox="0 0 {w2} {h2}" style="width:100%;height:auto;display:block">'
            f'<line x1="58" y1="{zero:.1f}" x2="{w2-40}" y2="{zero:.1f}" '
            f'stroke="var(--border)" stroke-width="1" stroke-dasharray="4 4"/>'
            f'<polyline points="{pts}" fill="none" stroke="var(--accent)" stroke-width="1.6"/>'
            f'<text x="58" y="16" fill="var(--foreground)" font-size="11" font-family="monospace" '
            f'font-weight="600">resultado acumulado — {acumulado:+.0f} pts em {len(curva)} trades</text>'
            f'<text x="52" y="{CY(hi)+3:.1f}" fill="var(--muted-foreground)" font-size="9" '
            f'font-family="monospace" text-anchor="end">{hi:.0f}</text>'
            f'<text x="52" y="{CY(lo)+3:.1f}" fill="var(--muted-foreground)" font-size="9" '
            f'font-family="monospace" text-anchor="end">{lo:.0f}</text>'
            f'</svg>'
        )

    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;font-family:var(--font,ui-sans-serif);color:var(--foreground);background:transparent}}
.wrap{{display:flex;flex-direction:column;gap:16px;padding:4px}}
.dica{{font-size:11px;color:var(--muted-foreground);font-family:monospace}}
.leg{{font-size:10px;color:var(--muted-foreground);font-family:monospace}}
</style></head><body><div class="wrap">
<p class="dica">fundo colorido = liquidez do book (verde bid, vermelho ask) · linha branca = mid · círculo = entrada, × = saída · tracejado azul = bordas das zonas</p>
{svg_curva}
{''.join(blocos)}
</div></body></html>"""
    saida = pasta / "a9_grafico.html"
    saida.write_text(html)
    print(f"escrito {saida} ({len(html)} bytes)")


if __name__ == "__main__":
    main()
