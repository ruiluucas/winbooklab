"""Grafico dos BLOCOS de captura usados: mostra o que vale, nao o dia todo.

LEITURA
    Cada linha e um dia. Faixa cinza = dia (00h-24h). Barra verde = bloco de
    captura que ENTRA na medicao (>= MIN_BLOCO). Barra vermelha fina = bloco
    descartado por ser curto. Traco apagado = tempo sem captura nenhuma.

    ▼ preenchido = trade valido, dentro de bloco e no pregao.
    ▼ vazado     = trade descartado (fora de bloco, ou fora do pregao).

    A ideia e uma so: o que esta verde foi medido; o resto nao existe.
"""
import json
import sys
from datetime import datetime
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ESC = 2.0


def carga_blocos(dia):
    """Lista de (inicio_min, fim_min) de captura, do banco ja extraido."""
    arq = Path(f"/tmp/cob_{dia}.json")
    if not arq.exists():
        return []
    cob = json.loads(arq.read_text())
    minutos = sorted(int(k) for k, v in cob.items() if v > 0)
    if not minutos:
        return []
    out, ini, ant = [], minutos[0], minutos[0]
    for m in minutos[1:]:
        if m - ant > 1:          # buraco > 1 min
            out.append((ini, ant + 1))
            ini = m
        ant = m
    out.append((ini, ant + 1))
    return out


def main():
    dados = json.loads(Path(sys.argv[1]).read_text())
    trades = json.loads(Path("/tmp/a9h2.json").read_text())["trades"]
    validos_ids = {(t["sessao_id"], t["ts_entrada"]) for t in dados["validos"]}
    MIN = dados["min_bloco_min"]
    dias = sorted(dados["blocos"])

    fig = plt.figure(figsize=(15, 8.4), dpi=110 * ESC)
    fig.patch.set_facecolor("#0a0a0c")
    gs = fig.add_gridspec(len(dias), 1, hspace=0.72, left=0.075, right=0.985,
                          top=0.845, bottom=0.05)

    for i, dia in enumerate(dias):
        ax = fig.add_subplot(gs[i])
        ax.set_facecolor("#0a0a0c")

        blocos = carga_blocos(dia)
        usados = [(datetime.fromisoformat(a).hour * 60 + datetime.fromisoformat(a).minute,
                   datetime.fromisoformat(b).hour * 60 + datetime.fromisoformat(b).minute)
                  for a, b in dados["blocos"][dia]]

        # faixa do dia
        ax.axhspan(0, 1, xmin=0, xmax=1, color="#16161a", zorder=0)

        for a, b in blocos:
            dur = b - a
            eh_usado = any(abs(a - u[0]) <= 1 and abs(b - u[1]) <= 1 for u in usados)
            cor = "#1c9e5c" if eh_usado else "#e5484d"
            alpha = 1.0 if eh_usado else 0.55
            ax.bar([a], [1], width=dur, color=cor, alpha=alpha,
                   linewidth=0, align="edge", zorder=3)

        # pregao
        ax.axvspan(600, 1020, color="#ffffff", alpha=0.028, zorder=1)
        for x in (600, 1020):
            ax.axvline(x, color="#8a8a8a", lw=0.8, ls="--", alpha=0.45, zorder=2)

        # trades
        for t in trades:
            if t["sessao_id"] != dia:
                continue
            h, mm = int(t["ts_entrada"][11:13]), int(t["ts_entrada"][14:16])
            tm = h * 60 + mm
            ok = (dia, t["ts_entrada"]) in validos_ids
            ganhou = t["pontos_liquidos"] > 0
            c = "#2ed684" if ganhou else "#ff5a5f"
            ax.plot([tm], [1.30], marker="v", ms=6.5, zorder=6,
                    color=c if ok else "none", markeredgecolor=c,
                    markeredgewidth=0.7 if ok else 1.3)

        ax.set_xlim(0, 24 * 60)
        ax.set_ylim(0, 1.55)
        ax.set_yticks([])
        ax.set_xticks([h * 60 for h in range(0, 25, 2)])
        ax.set_xticklabels([f"{h:02d}h" for h in range(0, 25, 2)],
                           color="#9a9a9a", fontsize=7 * ESC)
        for s in ax.spines.values():
            s.set_color("#2a2a2e")

        v = [t for t in dados["validos"] if t["sessao_id"] == dia]
        pts = sum(t["pontos_liquidos"] for t in v)
        horas = sum((datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()
                    for a, b in dados["blocos"][dia]) / 3600
        ax.text(0, 1.24,
                f"{dia}   {horas:.1f}h capturadas em {len(usados)} bloco(s)   ·   "
                f"{len(v)} trades · {pts:+.0f} pts"
                + (f" · {pts/len(v):+.2f}/op" if v else ""),
                transform=ax.transAxes, color="#d8d8d8",
                fontsize=8.4 * ESC, family="monospace", va="bottom")

    tv = dados["total_valido"]
    fig.text(0.075, 0.972, "BLOCOS DE CAPTURA USADOS", color="#e8e8e8",
             fontsize=13 * ESC, family="monospace", weight="bold")
    fig.text(0.075, 0.938,
             "verde = bloco entra na medição   ·   vermelho = bloco curto, descartado"
             f"   ·   ▼ cheio = trade válido, vazado = excluído   ·   mínimo {MIN:.0f} min",
             color="#9a9a9a", fontsize=7.6 * ESC, family="monospace")
    fig.text(0.075, 0.908,
             f"resultado: {tv:+.1f} pts em {len(dados['validos'])} trades  "
             f"(de {len(trades)} originais)   ·   descartado "
             f"{dados['total_tudo'] - tv:+.1f} pts",
             color="#c8c8c8", fontsize=8.4 * ESC, family="monospace")

    fig.savefig(sys.argv[2], facecolor="#0a0a0c", bbox_inches="tight")
    plt.close(fig)
    print(f"escrito {sys.argv[2]}")


if __name__ == "__main__":
    main()
