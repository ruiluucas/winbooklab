#!/usr/bin/env python3
"""bookmap_quadrado.py — bookmap escuro com a operação como quadradinho.

FORMATO COPIADO DO `bookmap_trade.py`, que é o que funcionou antes:
  - fundo escuro
  - heatmap BID (verde-azulado) e ASK (vermelho-alaranjado) SEPARADOS,
    com persistência do nível entre snapshots (o book é ESTADO)
  - mid branco
  - quadradinho do trade com CONTORNO FORTE e preenchimento transparente
    (alpha baixo — o retângulo não pode esconder o heatmap)

O QUE ESTAVA ERRADO na versão anterior:
  - fundo branco com heatmap escuro: o `imshow` com cmap escuro sobre branco
    produziu um borrão ilegível. A skill `trade-review-visuals` avisa: fundo
    escuro é requisito, não estilo.
  - `extent` do imshow com x = segundos inteiros, mas as colunas calculadas
    por `int((t-t0).total_seconds())`: os dois não batiam e o heatmap saiu
    deslocado/esticado.
  - sem persistência: só os instantes de atualização apareciam, e a liquidez
    parada — justamente a que segura o preço — sumia.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/bookmap_quadrado.py
"""
from __future__ import annotations

import os
import sys
from datetime import timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_v2_microestrutura as M       # noqa: E402
import limpeza_gap as LG                   # noqa: E402

ALVO, STOP, HORIZONTE = 50.0, 25.0, 240.0
SAIDA = Path(__file__).resolve().parent / "visual_v3" / "quadrados"

FUNDO = "#0d1117"
GRADE = "#1c2128"
BID_C = "#00c9a7"
ASK_C = "#ff5252"
TXT = "#c9d1d9"

CMAP_BID = LinearSegmentedColormap.from_list(
    "bid", [FUNDO, "#0a3b34", "#00775f", BID_C])
CMAP_ASK = LinearSegmentedColormap.from_list(
    "ask", [FUNDO, "#3b0f0f", "#8c1c1c", ASK_C])


def grade_book(bk, t0, t1, p_lo, p_hi, tick=5.0, nb_t=420):
    """Grid (preço × tempo) separado por lado, com persistência.

    O livro é estado: um nível com 300 contratos às 10:00:05 continua com 300
    às 10:00:06 se nenhum snapshot o alterou. Sem estender, só os instantes de
    atualização aparecem e a liquidez parada some do gráfico.
    """
    dur = (t1 - t0).total_seconds()
    precos = np.arange(p_lo, p_hi + tick, tick)
    gb = np.zeros((len(precos), nb_t))
    ga = np.zeros((len(precos), nb_t))
    if bk.empty or dur <= 0:
        return gb, ga, precos, 0

    postos = 0
    p95 = max(float(np.percentile(bk["volume"].fillna(0), 95)), 1.0)
    log95 = np.log1p(p95)

    for seg, grupo in bk.groupby(bk["ts"].dt.floor("s")):
        it = int((seg - t0).total_seconds())
        if not (0 <= it < nb_t):
            continue
        for preco, lado, vol in zip(grupo["preco"], grupo["lado"],
                                    grupo["volume"]):
            ip = int(round((preco - p_lo) / tick))
            if not (0 <= ip < len(precos)):
                continue
            v = 100.0 * min(1.0, np.log1p(vol or 0) / log95)
            # lado: 1 = ASK, 2 = BID (convenção do store, ver memória)
            if lado == 2:
                gb[ip, it] = max(gb[ip, it], v)
            else:
                ga[ip, it] = max(ga[ip, it], v)
            postos += 1

    # persistência
    for g in (gb, ga):
        for ip in range(len(precos)):
            linha = g[ip]
            cheias = np.flatnonzero(linha > 0)
            if len(cheias) < 2:
                continue
            for a, b in zip(cheias[:-1], cheias[1:]):
                if b - a > 1:
                    linha[a + 1:b] = linha[a]
    return gb, ga, precos, postos


def quadro(ax, dados, eventos, t0, t1, titulo, pad=15.0):
    s, bk = dados["s"], dados["book"]
    sub = s[(s.index >= t0) & (s.index <= t1)]
    if sub.empty:
        return 0
    p_lo = min(sub["bid"].min(), sub["ask"].min()) - pad
    p_hi = max(sub["bid"].max(), sub["ask"].max()) + pad
    dur = (t1 - t0).total_seconds()

    gb, ga, precos, postos = grade_book(bk, t0, t1, p_lo, p_hi)
    if postos:
        for g, cmap in ((gb, CMAP_BID), (ga, CMAP_ASK)):
            ax.imshow(np.ma.masked_where(g <= 0, g), aspect="auto",
                      origin="lower", cmap=cmap,
                      extent=[0, dur, precos[0], precos[-1]],
                      vmin=0, vmax=100, interpolation="bilinear", zorder=1)

    # mid
    xs = (sub.index - t0).total_seconds().to_numpy()
    ax.plot(xs, sub["mid"].to_numpy(), color="white", lw=1.1, alpha=.9,
            zorder=6)

    # ── os quadradinhos
    for e in eventos:
        d = 1 if e["lado"] > 0 else -1
        verde = e["res"] == "alvo"
        cor = BID_C if verde else ("#ff5252" if e["res"] == "stop" else "#8b949e")
        x0 = (e["ts"] - t0).total_seconds()
        x1 = (e["ts"] + timedelta(seconds=e["dur"]) - t0).total_seconds()
        y_ent, y_sai = e["entrada"], e["saida"]
        y0, y1 = min(y_ent, y_sai), max(y_ent, y_sai)
        # piso visual: o quadrado não pode desaparecer num trade de 4 s
        w = max(x1 - x0, dur * 0.006)
        h = max(y1 - y0, (p_hi - p_lo) * 0.008)
        # CONTORNE com linha grossa e preenchimento FORTE: alpha 0.30 sobre
        # heatmap escuro desaparece. O quadrado tem de ser o elemento mais
        # visível do quadro — é ele que o Rui quer ler.
        ax.add_patch(Rectangle((x0, y0), w, h,
                               facecolor=cor, alpha=0.55, edgecolor=cor,
                               lw=2.6, zorder=7))
        # contorno duplo: borda clara por fora para destacar sobre qualquer cor
        ax.add_patch(Rectangle((x0, y0), w, h, facecolor="none",
                               edgecolor="white", lw=3.4, alpha=.55,
                               zorder=6))
        # tampa superior (entrada) e inferior (saída) em linha cheia
        ax.plot([x0, x0 + w], [y_ent, y_ent], color="white", lw=1.4,
                zorder=9)
        ax.plot([x0, x0 + w], [y_sai, y_sai], color=cor, lw=2.4, zorder=9)

    ax.set_xlim(0, dur)
    ax.set_ylim(p_lo, p_hi)
    ax.set_facecolor(FUNDO)
    ax.set_title(titulo, fontsize=11, color=TXT, pad=8)
    ax.set_ylabel("preço (pts WIN)", fontsize=9, color=TXT)
    ax.set_xlabel("segundos", fontsize=9, color=TXT)
    ax.tick_params(colors=TXT, labelsize=7.5)
    ax.grid(color="white", alpha=0.05, lw=0.5, zorder=0)
    for sp in ax.spines.values():
        sp.set_color("#2a2a2e")
    return postos


def carrega(cur, dia):
    tk = M.carrega_ticks(cur, dia)
    bk = M.carrega_book(cur, dia)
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
        i_fim = min(int(ts.searchsorted(e["ts"] + timedelta(seconds=HORIZONTE))),
                    len(mid))
        mov = (mid[i:i_fim] - mid[i]) * lado
        if not len(mov):
            continue
        ia = np.flatnonzero(mov >= ALVO)
        is_ = np.flatnonzero(mov <= -STOP)
        if len(ia) and (not len(is_) or ia[0] < is_[0]):
            res, k = "alvo", int(ia[0])
        elif len(is_):
            res, k = "stop", int(is_[0])
        else:
            res, k = "expirou", len(mov) - 1
        out.append({
            "dia": dia, "ts": e["ts"], "i": i, "i_saida": i + k,
            "lado": lado, "entrada": float(mid[i]),
            "saida": float(mid[i + k]), "res": res,
            "dur": float((ts[i + k] - ts[i]).total_seconds()),
            "mfe": float(mov.max()), "mae": float(mov.min()),
        })
    return {"s": s, "book": bk, "tick": tk, "eventos": out}


def main() -> int:
    SAIDA.mkdir(parents=True, exist_ok=True)
    cur = M.conecta().cursor()
    dias = ("2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26")
    dados, todos = {}, []
    for d in dias:
        print(f"{d}…", flush=True)
        x = carrega(cur, d)
        if x:
            dados[d] = x
            todos += x["eventos"]
            print(f"  {len(x['eventos'])} eventos", flush=True)
    if not todos:
        return 1

    # 1. panorama do dia
    for d, x in dados.items():
        if not x["eventos"]:
            continue
        fig, ax = plt.subplots(figsize=(17, 7.5), facecolor=FUNDO)
        postos = quadro(ax, x, x["eventos"], x["s"].index[0], x["s"].index[-1],
                        f"{d} — Exaustão v2: {len(x['eventos'])} operações "
                        f"(verde=alvo, vermelho=stop)")
        fig.tight_layout()
        f = SAIDA / f"blocos_{d.replace('-','')}.png"
        fig.savefig(f, dpi=110, facecolor=FUNDO, bbox_inches="tight")
        plt.close(fig)
        print(f"  {f.name}  ({postos:,} células)", flush=True)

    # 2. melhores e piores, ±60/+240
    alvos = [e for e in todos if e["res"] == "alvo"]
    stops = [e for e in todos if e["res"] == "stop"]
    for rot, lista in (("melhores", sorted(alvos, key=lambda e: -e["mfe"])[:6]),
                       ("piores", sorted(stops, key=lambda e: e["mae"])[:6])):
        for n, e in enumerate(lista, 1):
            x = dados[e["dia"]]
            fig, ax = plt.subplots(figsize=(13, 6.4), facecolor=FUNDO)
            postos = quadro(
                ax, x, [e],
                e["ts"] - timedelta(seconds=60),
                e["ts"] + timedelta(seconds=240),
                f"{rot.upper()} #{n} — {e['ts']:%d/%m %H:%M:%S} "
                f"{'LONG' if e['lado'] > 0 else 'SHORT'}  "
                f"{e['entrada']:,.0f} → {e['saida']:,.0f}  "
                f"({e['res']}, {e['dur']:.0f}s, MFE {e['mfe']:+.0f})")
            fig.tight_layout()
            f = SAIDA / f"{rot}_{n:02d}_{e['dia'].replace('-','')}.png"
            fig.savefig(f, dpi=115, facecolor=FUNDO, bbox_inches="tight")
            plt.close(fig)
            print(f"  {f.name}  ({postos:,} células)", flush=True)

    print(f"\n{SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
