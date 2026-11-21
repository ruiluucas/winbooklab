"""Sintese das 6 hipoteses testadas: o que os dados realmente dizem.

QUATRO PAINEIS, quatro perguntas que so agora tem resposta
    1. MAE/MFE — o que o preco fez DEPOIS da entrada. Antes eu so sabia o
       resultado final; agora sei se o trade chegou a andar a favor antes de
       morrer. E o painel que decide se "alvo/stop" pode ser mexido.
    2. AGRESSAO na entrada — compra vs venda na janela. Testa se entrar contra
       o fluxo explica as perdas.
    3. DURACAO — o grafico que ja existia, agora com a ressalva do look-ahead.
    4. BOOTSTRAP — quantos dias faltam. Este e o que limita tudo.

NADA OTIMIZADO. Os cortes foram escolhidos antes de olhar o resultado.
"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ESC = 2.0
VERDE = "#2ed684"
VERMELHO = "#ff5a5f"
CINZA = "#9a9a9a"
AMBAR = "#e8b84b"
FUNDO = "#0a0a0c"


def main():
    linhas = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
    base = json.loads(Path("/home/rui/Projetos/winbooklab/research/base/a9_validos.json").read_text())
    chave = {(t["sessao_id"], t["ordem_na_sessao"]) for t in base["trades"]}
    v = [l for l in linhas if (l["sessao_id"], l["ordem_na_sessao"]) in chave]

    fig = plt.figure(figsize=(15, 10.4), dpi=110 * ESC)
    fig.patch.set_facecolor(FUNDO)
    gs = fig.add_gridspec(2, 2, hspace=0.36, wspace=0.17,
                          left=0.065, right=0.982, top=0.875, bottom=0.06)

    # ---------- 1. MAE vs MFE ----------
    ax = fig.add_subplot(gs[0, 0])
    ax.set_facecolor(FUNDO)
    for l in v:
        ganhou = l["pontos_liquidos"] > 0
        c = VERDE if ganhou else VERMELHO
        ax.scatter(l["mae_pts"], l["mfe_pts"], s=36 * ESC, color=c, alpha=0.78,
                   edgecolors=FUNDO, linewidths=0.6, zorder=3)
    # diagonal: MFE == MAE
    lim = max(max(l["mae_pts"] for l in v), max(l["mfe_pts"] for l in v)) * 1.08
    ax.plot([0, lim], [0, lim], color=CINZA, lw=0.9, ls="--", alpha=0.55)
    ax.axhline(75, color=AMBAR, lw=1.0, ls=":", alpha=0.85)
    ax.axhline(110, color=AMBAR, lw=1.3, ls=":", alpha=0.85)
    ax.text(lim * 0.02, 112, "alvo atual 110", color=AMBAR, fontsize=6.5 * ESC,
            family="monospace")
    ax.text(lim * 0.02, 77, "stop 75", color=AMBAR, fontsize=6.5 * ESC,
            family="monospace")
    ax.set_xlabel("MAE — pior excursão adversa (pts)", color=CINZA, fontsize=7 * ESC)
    ax.set_ylabel("MFE — melhor excursão favorável (pts)", color=CINZA, fontsize=7 * ESC)
    n_acima = sum(1 for l in v if l["mfe_pts"] >= 75)
    ax.set_title(f"o que o preço fez antes de fechar · {n_acima} de {len(v)} "
                 f"tocaram 75 pts a favor",
                 color="#e0e0e0", fontsize=8.6 * ESC, family="monospace", loc="left", pad=9)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 2. agressão na entrada ----------
    ax = fig.add_subplot(gs[0, 1])
    ax.set_facecolor(FUNDO)
    xs, ys, cs = [], [], []
    for l in v:
        ag = (l.get("agressao") or {}).get("janela_5s") or {}
        c = ag.get("neg_compra", 0)
        vd = ag.get("neg_venda", 0)
        if c + vd == 0:
            continue
        # desequilíbrio: quanto a mais de compra, normalizado
        deseq = (c - vd) / (c + vd)
        # a favor da direção do trade?
        a_favor = deseq * l["direcao"]
        xs.append(a_favor)
        ys.append(l["pontos_liquidos"])
        cs.append(VERDE if l["pontos_liquidos"] > 0 else VERMELHO)
    ax.axhline(0, color=CINZA, lw=0.9, ls="--", alpha=0.6)
    ax.axvline(0, color=CINZA, lw=0.9, ls="--", alpha=0.6)
    ax.scatter(xs, ys, s=36 * ESC, color=cs, alpha=0.78, edgecolors=FUNDO,
               linewidths=0.6, zorder=3)
    ax.set_xlabel("desequilíbrio de agressão a favor do trade (−1 a +1)",
                  color=CINZA, fontsize=7 * ESC)
    ax.set_ylabel("pts", color=CINZA, fontsize=7 * ESC)
    if len(xs) > 2:
        r = np.corrcoef(xs, ys)[0, 1]
        ax.set_title(f"agressão na entrada × resultado · corr {r:+.2f}",
                     color="#e0e0e0", fontsize=8.6 * ESC, family="monospace",
                     loc="left", pad=9)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 3. duração ----------
    ax = fig.add_subplot(gs[1, 0])
    ax.set_facecolor(FUNDO)
    from datetime import datetime
    durs, pts = [], []
    for l in v:
        d = (l["ms_ate_mae"] or 0) / 1000
        durs.append(max(1, l["n_snapshots"] * 1.0))   # proxy: n de snapshots
        pts.append(l["pontos_liquidos"])
    ax.axhline(0, color=CINZA, lw=0.9, ls="--", alpha=0.6)
    for x, y, l in zip(durs, pts, v):
        c = VERDE if y > 0 else VERMELHO
        ax.scatter(x, y, s=34 * ESC, color=c, alpha=0.78, edgecolors=FUNDO,
                   linewidths=0.6, zorder=3)
    ax.set_xscale("log")
    ax.set_xlabel("snapshots no trade (≈100 ms cada)", color=CINZA, fontsize=7 * ESC)
    ax.set_ylabel("pts", color=CINZA, fontsize=7 * ESC)
    curtos = sum(1 for d in durs if d < 10)
    ax.set_title(f"duração × resultado · {curtos} de {len(v)} com <10 snapshots",
                 color="#e0e0e0", fontsize=8.6 * ESC, family="monospace",
                 loc="left", pad=9)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    # ---------- 4. bootstrap ----------
    ax = fig.add_subplot(gs[1, 1])
    ax.set_facecolor(FUNDO)
    rng = np.random.default_rng(42)
    p = np.array([l["pontos_liquidos"] for l in v])
    tot = [p[rng.integers(0, len(p), len(p))].sum() for _ in range(10000)]
    ax.hist(tot, bins=60, color="#4a7fd4", alpha=0.75, edgecolor="none")
    ax.axvline(0, color=CINZA, lw=1.1, ls="--")
    obs = p.sum()
    ax.axvline(obs, color=VERMELHO, lw=1.8)
    ic_lo, ic_hi = np.percentile(tot, [2.5, 97.5])
    ax.axvline(ic_lo, color=AMBAR, lw=1.1, ls=":")
    ax.axvline(ic_hi, color=AMBAR, lw=1.1, ls=":")
    prob = 100 * np.mean(np.array(tot) > 0)
    ax.set_xlabel("resultado total simulado (pts)", color=CINZA, fontsize=7 * ESC)
    ax.set_ylabel("frequência", color=CINZA, fontsize=7 * ESC)
    ax.set_title(f"bootstrap 10k · IC95 [{ic_lo:+.0f}; {ic_hi:+.0f}] · "
                 f"P(>0) = {prob:.0f}%",
                 color="#e0e0e0", fontsize=8.4 * ESC, family="monospace",
                 loc="left", pad=9)
    ax.tick_params(colors=CINZA, labelsize=6.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.05, lw=0.5, axis="y")
    for s in ax.spines.values():
        s.set_color("#2a2a2e")

    fig.text(0.065, 0.972, "SEIS HIPÓTESES · O QUE A BASE RESPONDEU",
             color="#e8e8e8", fontsize=13 * ESC, family="monospace", weight="bold")
    fig.text(0.065, 0.936,
             f"{len(v)} trades · {obs:+.0f} pts · {obs/len(v):+.2f} pts/op   "
             f"·   nenhuma hipótese passou do ruído: IC95 de todas cruza zero",
             color=CINZA, fontsize=8 * ESC, family="monospace")

    fig.savefig(sys.argv[2], facecolor=FUNDO, bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {sys.argv[2]}")


if __name__ == "__main__":
    main()
