"""Desenha o bookmap com as entradas do A9 e a curva de resultado.

ENTRADA
    /tmp/a9r.json     — trades + marcas de tempo (de `mede_a9_relogio.py`)
    /tmp/heat_<dia>.json — celulas do book (de `heat_dia.py`)

O QUE O GRAFICO TENTA MOSTRAR
    1. ONDE a liquidez estava (heatmap do book) — verde bid, vermelho ask.
       A leitura util nao e "tem cor", e onde a cor se concentra: parede de
       liquidez perto do nivel marca rejeicao; cor fina e mercado andando.
    2. ONDE o A9 entrou (circulo) e saiu (x), ligados por uma linha na cor do
       resultado. Vermelho = perdeu, verde = ganhou.
    3. QUANTO acumulou ao longo dos dias (curva).

EIXO DE TEMPO REAL, NAO INDICE
    X e a hora do evento, nao a posicao no array. Com X por indice, um trecho
    parado (mercado lento) apareceria esticado e um trecho movido comprimido —
    e a leitura de "entrou aqui naquele momento" seria falsa.

POR QUE AGREGAR O HEATMAP
    83 mil snapshots x 641 precos por dia = dezenas de MB de SVG. Uma celula
    por minuto e por faixa de 5 pts da ~6 mil celulas e mantem a leitura.
"""
import json
import sys
from pathlib import Path

W, H = 1040, 400
M_ESQ, M_DIR, M_TOPO, M_BASE = 64, 20, 34, 42

LADO_COR = {"bid": (32, 150, 95), "ask": (205, 75, 80)}


def carrega(dia):
    p = Path(f"/tmp/heat_{dia}.json")
    if not p.exists():
        return []
    return json.loads(p.read_text())


def seg(hhmmss):
    p = hhmmss.split(":")
    return int(p[0]) * 3600 + int(p[1]) * 60 + int(p[2])


def seg_iso(iso):
    """'2026-11-16 10:11:19.686682-03:00' -> (dia, segundos do dia)"""
    if not iso:
        return None, None
    dia = iso[:10]
    hora = iso[11:19]
    return dia, seg(hora)


def desenha_dia(dia, heat, trades, mids):
    """Um painel: heatmap + mid + trades do dia."""
    if not mids:
        return ""
    precos = [p for _, p in mids]
    p_min, p_max = min(precos), max(precos)
    if p_max == p_min:
        p_max = p_min + 1
    pad = (p_max - p_min) * 0.06
    p_min -= pad
    p_max += pad

    ts_mid = [m[0] for m in mids]
    t_min, t_max = min(ts_mid), max(ts_mid)
    if t_max == t_min:
        t_max = t_min + 1

    def X(t):
        return M_ESQ + (W - M_ESQ - M_DIR) * (t - t_min) / (t_max - t_min)

    def Y(p):
        return M_TOPO + (H - M_TOPO - M_BASE) * (1 - (p - p_min) / (p_max - p_min))

    out = []

    # --- heatmap ---
    cel = []
    for hora, preco, vol, lado in heat:
        t = seg(hora)
        if t_min <= t <= t_max:
            cel.append((t, preco, vol or 0, lado))
    if cel:
        vmax = max(c[2] for c in cel) or 1
        xs = sorted({round(X(c[0]), 1) for c in cel})
        ys = sorted({round(Y(c[1]), 1) for c in cel})
        lw = (W - M_ESQ - M_DIR) / max(1, len(xs)) * 1.05
        lh = (H - M_TOPO - M_BASE) / max(1, len(ys)) * 1.05
        for t, preco, vol, lado in cel:
            a = 0.08 + 0.55 * (vol / vmax)
            r, g, b = LADO_COR[lado]
            out.append(f'<rect x="{X(t):.1f}" y="{Y(preco):.1f}" width="{lw:.1f}" '
                       f'height="{lh:.1f}" fill="rgb({r},{g},{b})" opacity="{a:.2f}"/>')

    # --- mid ---
    passo = max(1, len(mids) // 1500)
    pts = " ".join(f"{X(mids[i][0]):.1f},{Y(mids[i][1]):.1f}" for i in range(0, len(mids), passo))
    out.append(f'<polyline points="{pts}" fill="none" stroke="var(--foreground)" '
               f'stroke-width="1" opacity="0.8"/>')

    # --- trades ---
    do_dia = [t for t in trades if t["sessao_id"] == dia]
    for t in do_dia:
        cor = "#2fbf71" if t["pontos_liquidos"] > 0 else "#e5484d"
        xe, ye = X_seg(t.get("_t_entrada"), t_min, t_max, X), Y(t["entrada"])
        xs, ys = X_seg(t.get("_t_saida"), t_min, t_max, X), Y(t["saida"])
        if xe is None or xs is None:
            continue
        out.append(f'<line x1="{xe:.1f}" y1="{ye:.1f}" x2="{xs:.1f}" y2="{ys:.1f}" '
                   f'stroke="{cor}" stroke-width="1.4" opacity="0.9"/>')
        out.append(f'<circle cx="{xe:.1f}" cy="{ye:.1f}" r="3.4" fill="{cor}"/>')
        out.append(f'<path d="M{xs-3:.1f},{ys-3:.1f} l6,6 M{xs+3:.1f},{ys-3:.1f} l-6,6" '
                   f'stroke="{cor}" stroke-width="1.6"/>')

    # --- eixos ---
    for k in range(5):
        p = p_min + (p_max - p_min) * k / 4
        out.append(f'<text x="{M_ESQ-6}" y="{Y(p)+3:.1f}" fill="var(--muted-foreground)" '
                   f'font-size="9" font-family="monospace" text-anchor="end">{p:.0f}</text>')
    for k in range(6):
        t = t_min + (t_max - t_min) * k / 5
        out.append(f'<text x="{X(t):.1f}" y="{H-M_BASE+14}" fill="var(--muted-foreground)" '
                   f'font-size="9" font-family="monospace" text-anchor="middle">'
                   f'{int(t//3600):02d}:{int(t%3600//60):02d}</text>')

    tot = sum(t["pontos_liquidos"] for t in do_dia)
    acertos = sum(1 for t in do_dia if t["pontos_liquidos"] > 0)
    out.append(f'<text x="{M_ESQ}" y="20" fill="var(--foreground)" font-size="11.5" '
               f'font-family="monospace" font-weight="700">{dia}</text>')
    out.append(f'<text x="{M_ESQ+86}" y="20" fill="var(--muted-foreground)" font-size="10" '
               f'font-family="monospace">{len(do_dia)} trades · {tot:+.0f} pts · '
               f'acerto {100*acertos/max(1,len(do_dia)):.0f}%</text>')

    return f'<svg viewBox="0 0 {W} {H}" style="width:100%;height:auto;display:block">' + "".join(out) + "</svg>"


def X_seg(t, t_min, t_max, X):
    if t is None:
        return None
    if not (t_min <= t <= t_max):
        return None
    return X(t)


def curva_tudo(trades, W2=W, H2=180):
    pnls = [t["pontos_liquidos"] for t in trades]
    if not pnls:
        return ""
    acum, ys = 0.0, [0.0]
    for p in pnls:
        acum += p
        ys.append(acum)
    lo, hi = min(0, min(ys)), max(0, max(ys))
    if hi == lo:
        hi = lo + 1

    def CX(i):
        return 64 + (W2 - 64 - 20) * i / max(1, len(ys) - 1)

    def CY(v):
        return 30 + (H2 - 30 - 34) * (1 - (v - lo) / (hi - lo))

    pts = " ".join(f"{CX(i):.1f},{CY(v):.1f}" for i, v in enumerate(ys))
    z = CY(0)
    # marcas de sessao
    marcas, vistos = [], set()
    for i, t in enumerate(trades):
        sid = t["sessao_id"]
        if sid not in vistos:
            vistos.add(sid)
            marcas.append(f'<line x1="{CX(i):.1f}" y1="30" x2="{CX(i):.1f}" y2="{H2-34}" '
                          f'stroke="var(--border)" stroke-width="0.8" stroke-dasharray="2 3"/>'
                          f'<text x="{CX(i)+3:.1f}" y="{H2-22}" fill="var(--muted-foreground)" '
                          f'font-size="8" font-family="monospace">{sid[5:]}</text>')

    return (f'<svg viewBox="0 0 {W2} {H2}" style="width:100%;height:auto;display:block">'
            f'{"".join(marcas)}'
            f'<line x1="64" y1="{z:.1f}" x2="{W2-20}" y2="{z:.1f}" stroke="var(--border)" '
            f'stroke-width="1" stroke-dasharray="4 4"/>'
            f'<polyline points="{pts}" fill="none" stroke="var(--accent)" stroke-width="1.8"/>'
            f'<text x="64" y="18" fill="var(--foreground)" font-size="11.5" font-family="monospace" '
            f'font-weight="700">resultado acumulado — {acum:+.0f} pts em {len(pnls)} trades</text>'
            f'<text x="58" y="{CY(hi)+3:.1f}" fill="var(--muted-foreground)" font-size="9" '
            f'font-family="monospace" text-anchor="end">{hi:.0f}</text>'
            f'<text x="58" y="{CY(lo)+3:.1f}" fill="var(--muted-foreground)" font-size="9" '
            f'font-family="monospace" text-anchor="end">{lo:.0f}</text>'
            f'</svg>')


def main():
    dados = json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else json.loads(
        Path("/tmp/a9r.json").read_text())

    trades = dados["trades"]
    marcas = dados.get("marcas", [])

    # casa marcas com trades: cada entrada seguida de sua saida
    mi = 0
    for t in trades:
        # a marca de entrada e a proxima do dia
        while mi < len(marcas):
            dia, s = seg_iso(marcas[mi][0])
            if dia == t["sessao_id"]:
                t["_t_entrada"] = s
                mi += 1
                break
            mi += 1
    # saida: a proxima marca do mesmo dia depois da entrada
    for t in trades:
        te = t.get("_t_entrada")
        if te is None:
            continue
        cand = [seg_iso(m[0]) for m in marcas]
        fut = [s for (d, s) in cand if d == t["sessao_id"] and s is not None and s >= te]
        t["_t_saida"] = fut[1] if len(fut) > 1 else te

    dias = sorted({t["sessao_id"] for t in trades})
    blocos = []
    for dia in dias:
        heat = carrega(dia)
        # mids do dia para o eixo
        mids = []
        for h, preco, vol, lado in heat:
            mids.append((seg(h), preco))
        blocos.append(desenha_dia(dia, heat, trades, mids))

    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
body{{margin:0;font-family:var(--font,ui-sans-serif);color:var(--foreground);background:transparent}}
.wrap{{display:flex;flex-direction:column;gap:14px;padding:2px}}
.leg{{font-size:10.5px;color:var(--muted-foreground);font-family:monospace;line-height:1.5}}
</style></head><body><div class="wrap">
<p class="leg">fundo: liquidez do book (verde bid · vermelho ask) &nbsp;|&nbsp; linha branca: mid
&nbsp;|&nbsp; ● entrada &nbsp; × saída &nbsp;|&nbsp; verde ganhou, vermelho perdeu</p>
{curva_tudo(trades)}
{''.join(blocos)}
</div></body></html>"""
    out = Path("/home/rui/Projetos/winbooklab/app/a9book.html")
    out.write_text(html)
    print(f"escrito {out} ({len(html)} bytes)")


if __name__ == "__main__":
    main()
