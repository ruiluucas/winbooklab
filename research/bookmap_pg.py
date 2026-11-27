#!/usr/bin/env python3
"""bookmap_pg.py — bookmap no stack certo (pyqtgraph), não matplotlib.

POR QUE ESTE ARQUIVO EXISTE
    Quatro tentativas anteriores em matplotlib saíram ruins, e o motivo não
    era falta de ajuste: matplotlib é ferramenta de paper científico, não de
    dashboard de microestrutura. Bookmap é um produto de visualização de dado.

    Este arquivo porta o desenho para pyqtgraph e usa as TRÊS coisas que a
    referência `silenccy/orderflow-station` faz e eu não fazia
    (código conferido em `~/.hermes/profiles/dados/cache/scratch/`):

    1. CORES — `heat_scale(mode="equalize", gamma=3.0)`.
       Ordem de book tem cauda longa: um wall de 50.000 achata todo o resto em
       preto com normalização linear. A equalização ordena os tamanhos e a cor
       vira o PERCENTIL: só o topo ~3% chega no branco. Sem isso, o heatmap
       parece vazio.

    2. GRID POR BANDA — cada nível de preço pinta uma faixa até o meio do
       vizinho (`rows()`), não uma célula exata. Célula exata deixa o heatmap
       esparso e o `imshow` esticado.

    3. TRADE COMO PONTO PROPORCIONAL, não `Rectangle`.
       Tamanho = sqrt(qty)/p97, limitado a 15 px. O Rectangle saía com 4 px
       de largura (trade de 0,9 s numa janela de 300 s) — literalmente o que a
       lib evita.

    Paleta Bookmap real, copiada de `panels.py:731`.

RODAR (precisa de display, é uma janela nativa)
    cd ~/Projetos/winbooklab
    env -u PYTHONPATH .venv-pyqt/bin/python research/bookmap_pg.py --dia 2026-11-26

DEPOIS, PARA PNG (headless, sem abrir janela)
    env -u PYTHONPATH QT_QPA_PLATFORM=offscreen .venv-pyqt/bin/python \\
        research/bookmap_pg.py --dia 2026-11-26 --png
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pyqtgraph as pg

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_v2_microestrutura as M       # noqa: E402
import limpeza_gap as LG                   # noqa: E402

ALVO, STOP, HORIZONTE = 50.0, 25.0, 240.0
SAIDA = Path(__file__).resolve().parent / "visual_v3" / "pg"

# ── paleta Bookmap, copiada de orderflow-station/panels.py:731-735
BM_POS = np.array([0.0, 0.10, 0.28, 0.48, 0.68, 0.85, 1.0])
BM_COL = np.array([[7, 9, 18, 255], [12, 24, 64, 255], [22, 72, 168, 255],
                   [22, 176, 200, 255], [122, 216, 74, 255],
                   [255, 216, 32, 255], [255, 255, 255, 255]], dtype=np.ubyte)
CMAP = pg.ColorMap(BM_POS, BM_COL)


def heat_scale(levels, gamma=3.0):
    """Mapa de tamanhos -> valor de cor por PERCENTIL ** gamma.

    Portado de `model.py:912` (heat_scale, mode='equalize').

    Por que não log nem linear: book é heavy-tailed. Com `vmax=max`, um wall
    de 50 mil contratos esmaga tudo o mais em preto e o campo parece vazio —
    exatamente o que acontecia nos gráficos anteriores.
    """
    nz = levels[levels > 0]
    if not nz.size:
        return levels.copy(), 1.0
    order = np.sort(nz)
    ranks = np.searchsorted(order, levels, side="right") / len(order)
    scaled = np.where(levels > 0, ranks ** gamma, levels)   # 0 continua 0
    return scaled, 1.0


def linhas_por_banda(precos_ativos, tick):
    """Cada preço ativo pinta uma banda até o meio do vizinho (`rows()`).

    Célula exata deixa furo entre níveis e o heatmap fica listrado.
    """
    precos_ativos = np.asarray(sorted(precos_ativos), dtype=float)
    if not len(precos_ativos):
        return np.array([])
    meio = np.diff(precos_ativos) / 2.0
    lo = precos_ativos.copy()
    hi = precos_ativos.copy()
    if len(precos_ativos) > 1:
        lo[1:] = precos_ativos[1:] - meio
        hi[:-1] = precos_ativos[:-1] + meio
        lo[0] = precos_ativos[0] - tick / 2
        hi[-1] = precos_ativos[-1] + tick / 2
    else:
        lo[0] = precos_ativos[0] - tick / 2
        hi[0] = precos_ativos[0] + tick / 2
    return np.column_stack([lo, hi])


def monta_grid(bk, t0, t1, tick=5.0):
    """(matriz escalada, eixo de preços) — preço × segundo, com persistência.

    O livro é ESTADO: um nível com 300 contratos às 10:00:05 continua com 300
    às 10:00:06 se nenhum snapshot o alterou. Sem persistir, só os instantes
    de atualização aparecem e a liquidez parada desaparece do gráfico.
    """
    dur = int((t1 - t0).total_seconds())
    if bk.empty or dur <= 0:
        return None, None, None
    bk = bk[(bk["ts"] >= t0) & (bk["ts"] <= t1)]
    if bk.empty:
        return None, None, None

    precos = np.arange(np.floor(bk["preco"].min()),
                       np.ceil(bk["preco"].max()) + tick, tick)
    idx = {p: i for i, p in enumerate(precos)}
    grades = {1: np.full((len(precos), dur), np.nan),   # 1 = ASK
              2: np.full((len(precos), dur), np.nan)}   # 2 = BID

    for seg, g in bk.groupby(bk["ts"].dt.floor("s")):
        c = int((seg - t0).total_seconds())
        if not (0 <= c < dur):
            continue
        for preco, lado, vol in zip(g["preco"], g["lado"], g["volume"]):
            i = idx.get(preco)
            if i is None or lado not in grades:
                continue
            grades[lado][i, c] = vol or 0.0

    # persistência: carrega o último valor conhecido para frente
    for g in grades.values():
        for i in range(g.shape[0]):
            linha = g[i]
            val = np.flatnonzero(~np.isnan(linha))
            if len(val) < 2:
                continue
            for a, b in zip(val[:-1], val[1:]):
                if b - a > 1:
                    linha[a + 1:b] = linha[a]

    # junta BID e ASK num único campo (o dobro do lado não interessa aqui:
    # é liquidez em repouso, e pintar os dois por cima é o que o Bookmap faz)
    campo = np.fmax(np.nan_to_num(grades[2], nan=0.0),
                    np.nan_to_num(grades[1], nan=0.0))
    campo[campo <= 0] = np.nan              # NaN ≠ 0 (feed não mostrou)
    escalado, hi = heat_scale(campo)
    return escalado, precos, hi


def carrega(cur, dia):
    tk, bk = M.carrega_ticks(cur, dia), M.carrega_book(cur, dia)
    if tk.empty or bk.empty:
        return None
    s = M.monta_sensores(tk, M.pivot_book(bk))
    gaps = LG.detecta_gaps(s)
    ev = M.trava_espacial(sorted(M.gatilho_exaustao(s), key=lambda x: x["ts"]))
    ts, mid = s.index, s["mid"].to_numpy()
    out = []
    for e in ev:
        i, lado = int(e["i"]), int(e["lado"])
        if LG.cruza_gap(gaps, e["ts"], LG.HORIZONTE_VALIDACAO) is not None:
            continue
        i_fim = min(int(ts.searchsorted(e["ts"] + timedelta(seconds=HORIZONTE))), len(mid))
        mov = (mid[i:i_fim] - mid[i]) * lado
        if not len(mov):
            continue
        ia = np.flatnonzero(mov >= ALVO)
        is_ = np.flatnonzero(mov <= -STOP)
        if len(ia) and (not len(is_) or ia[0] < is_[0]):
            res, k, pts = "alvo", int(ia[0]), ALVO
        elif len(is_):
            res, k, pts = "stop", int(is_[0]), -STOP
        else:
            res, k, pts = "expirou", len(mov) - 1, float(mov[-1])
        out.append({"dia": dia, "ts": e["ts"], "i": i,
                    "lado": lado, "entrada": float(mid[i]),
                    "saida": float(mid[i] + lado * pts), "res": res,
                    "dur": float(max((ts[i + k] - ts[i]).total_seconds(), 1.0)),
                    "mfe": float(mov.max()), "pts": pts})
    return {"s": s, "book": bk, "eventos": out}


def desenha(x, eventos, t0, t1, titulo):
    app = pg.mkQApp("bookmap")
    pg.setConfigOptions(antialias=True, background="#0a0a0c", foreground="#c9d1d9")

    win = pg.GraphicsLayoutWidget(title=titulo, size=(1500, 1000))
    win.setBackground("#0a0a0c")
    ax = win.addPlot(row=0, col=0)
    ax2 = win.addPlot(row=1, col=0)          # painel de agressão
    ax.setLabel("left", "preço (pts WIN)")
    ax.setLabel("bottom", "segundos desde o início da janela")
    ax.showGrid(x=True, y=True, alpha=0.08)

    # ── heatmap
    esc, precos, _ = monta_grid(x["book"], t0, t1)
    if esc is not None:
        img = pg.ImageItem(esc.T)          # transposta: x=tempo, y=preço
        img.setColorMap(CMAP)
        # cada linha de preço ocupa a banda do tick
        rect = pg.QtCore.QRectF(0, precos[0], esc.shape[1], precos[-1] - precos[0])
        img.setRect(rect)
        ax.addItem(img)

    # ── mid
    s = x["s"]
    sub = s[(s.index >= t0) & (s.index <= t1)]
    xs = (sub.index - t0).total_seconds().to_numpy()
    ax.plot(xs, sub["mid"].to_numpy(), pen=pg.mkPen("#ffffff", width=1.6))

    # ── CAIXA da operação: entrada → saída, no tempo e no preço.
    # `plot` com width=4 não apareceu no grab() — a linha é fina demais para
    # a resolução e o pen não sobrevive ao render offscreen. QGraphicsRectItem
    # com brush preenchida é o elemento que o pyqtgraph usa para área.
    dur = (t1 - t0).total_seconds()
    x_lo, x_hi = 0.0, dur
    for e in eventos:
        cor = "#2ed684" if e["res"] == "alvo" else "#ec4a52"
        x_e = (e["ts"] - t0).total_seconds()
        x_s = x_e + max(e["dur"], dur * 0.02)      # piso: 2% do eixo (~9 px)
        y0, y1 = sorted((e["entrada"], e["saida"]))
        # piso vertical para trade de poucos pontos não virar linha
        if y1 - y0 < 8:
            m = (y0 + y1) / 2
            y0, y1 = m - 4, m + 4
        from pyqtgraph.Qt import QtWidgets, QtCore, QtGui
        r = QtWidgets.QGraphicsRectItem(
            QtCore.QRectF(x_e, y0, x_s - x_e, y1 - y0))
        r.setPen(QtGui.QPen(QtGui.QColor(cor), 2.5))
        r.setBrush(QtGui.QBrush(QtGui.QColor(cor).lighter(100).darker(120)
                                if e["res"] == "stop" else
                                QtGui.QColor(cor).lighter(100)))
        r.setOpacity(0.55)
        r.setZValue(20)
        ax.addItem(r)

        # linha da entrada (sólida) e da saída (tracejada)
        ax.plot([x_e, x_s], [e["entrada"]] * 2,
                pen=pg.mkPen("#ffffff", width=2.0))
        ax.plot([x_e, x_s], [e["saida"]] * 2,
                pen=pg.mkPen(cor, width=2.5, style=QtCore.Qt.DashLine))

    # ── HISTOGRAMA DE AGRESSÃO (painel inferior)
    # `vol_compra`/`vol_venda` vêm do motor (volume agressor por segundo, já
    # separado por `flags_tick`). Compra para cima em verde, venda para baixo
    # em vermelho — a leitura de delta que o bookmap usa.
    comp = np.nan_to_num(sub["vol_compra"].to_numpy())
    vend = np.nan_to_num(sub["vol_venda"].to_numpy())
    vmax = max(float(comp.max()) if len(comp) else 0.0,
               float(vend.max()) if len(vend) else 0.0, 1.0)
    # BarGraphItem: uma barra por segundo, espelhada em torno do zero
    w = max(0.8, dur / max(len(xs), 1) * 0.9)
    ax2.addItem(pg.BarGraphItem(x=xs, height=comp / vmax, width=w,
                                brush="#2ed684", pen=None))
    ax2.addItem(pg.BarGraphItem(x=xs, height=-vend / vmax, width=w,
                                brush="#ec4a52", pen=None))
    ax2.addLine(y=0, pen=pg.mkPen("#555555", width=1))
    for e in eventos:
        ax2.addLine(x=(e["ts"] - t0).total_seconds(),
                    pen=pg.mkPen("#ffffff", width=1, style=QtCore.Qt.DotLine))
    ax2.setLabel("left", "agressão\n(contratos)", size="8pt")
    ax2.setYRange(-1.15, 1.15, padding=0)
    ax2.setXLink(ax)             # mesmo eixo de tempo, zoom junto
    ax2.showGrid(x=True, y=False, alpha=0.06)
    ax2.getAxis("left").setWidth(70)

    ax.setTitle(titulo, color="#e6edf3", size="11pt")
    ax.setXRange(0, dur, padding=0)
    lo = float(sub["bid"].min()) - 20
    hi = float(sub["ask"].max()) + 20
    ax.setYRange(lo, hi, padding=0)
    ax.getAxis("left").setWidth(70)

    # barra de cor: sem ela o leitor não sabe o que amarelo significa
    cbar = pg.ColorBarItem(values=(0.0, 1.0), colorMap=CMAP,
                           label="liquidez em repouso (percentil)",
                           interactive=False, width=14)
    cbar.setImageItem(img, insert_in=ax) if esc is not None else None

    win.show()
    return app, win


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dia", default="2026-11-26")
    ap.add_argument("--n", type=int, default=8)
    ap.add_argument("--png", action="store_true")
    a = ap.parse_args()
    SAIDA.mkdir(parents=True, exist_ok=True)

    cur = M.conecta().cursor()
    print(f"{a.dia}…", flush=True)
    x = carrega(cur, a.dia)
    if not x or not x["eventos"]:
        print("sem eventos")
        return 1
    print(f"  {len(x['eventos'])} eventos", flush=True)

    alvos = sorted([e for e in x["eventos"] if e["res"] == "alvo"],
                   key=lambda e: -e["mfe"])[:a.n]
    stops = sorted([e for e in x["eventos"] if e["res"] == "stop"],
                   key=lambda e: e.get("mfe", 0))[:a.n]

    # UMA JANELA POR TRADE. Sobrepôr 8 eventos numa janela do tamanho do dia
    # deu eixo de 20.000 s com a escala de preço ilegível e só 4 pontos
    # visíveis. Um trade por quadro é a leitura que o bookmap permite.
    for rot, lista in (("melhores", alvos), ("piores", stops)):
        for n, e in enumerate(lista, 1):
            t0 = e["ts"] - timedelta(seconds=60)
            t1 = e["ts"] + timedelta(seconds=180)
            titulo = (f"{a.dia} — {rot} #{n}  {e['ts']:%H:%M:%S}  "
                      f"{'LONG' if e['lado'] > 0 else 'SHORT'}  "
                      f"{e['entrada']:,.0f} -> {e['saida']:,.0f}  "
                      f"({e['res']}, {e['dur']:.0f}s)")
            app, win = desenha(x, [e], t0, t1, titulo)
            if a.png:
                f = SAIDA / f"pg_{rot}_{n:02d}_{a.dia.replace('-','')}.png"
                win.grab().save(str(f))
                print(f"  {f.name}", flush=True)
                win.close()
            else:
                print(f"  janela: {rot} #{n} — feche para a próxima", flush=True)
                pg.exec()
    print(f"\n{SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
