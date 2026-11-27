#!/usr/bin/env python3
"""diagnostico_mecanismo.py — o que diferencia melhores de piores, medido.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/diagnostico_mecanismo.py

RESPONDE AS 3 PERGUNTAS DO ROTEIRO, COM NÚMERO, NÃO COM OLHO

  1. Os stops se agrupam no meio de tendências fortes?  -> mede inclinação
     da pernada anterior e classifica cada evento por regime (tendência a
     favor / contra / lateral).
  2. O que difere nos 30–60 s antes: inclinação e liquidez passiva.
  3. Quantos chegam a +20/+35 antes de voltar no stop? -> distribuição de MFE
     dos eventos que terminaram em stop. Se a maioria passa de +20, o problema
     é saída, não direção.

SAÍDA em research/visual_v3/
  diagnostico_mfe.png        distribuição de MFE dos stops
  diagnostico_regime.png     taxa de acerto por regime de tendência
  diagnostico_pre.png        o que acontece nos 60 s antes do disparo
  diagnostico.txt            os números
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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_v2_microestrutura as M       # noqa: E402
import limpeza_gap as LG                   # noqa: E402

SAIDA = Path(__file__).resolve().parent / "visual_v3"
ALVO, STOP, HORIZONTE = 50.0, 25.0, 240.0
JAN_PRE = 60.0      # janela antes do disparo


def monta(cur, dia: str):
    tk = M.carrega_ticks(cur, dia)
    bk = M.carrega_book(cur, dia)
    if tk.empty or bk.empty:
        return None
    s = M.monta_sensores(tk, M.pivot_book(bk))
    gaps = LG.detecta_gaps(s)
    ev = M.trava_espacial(sorted(M.gatilho_exaustao(s), key=lambda x: x["ts"]))
    ev = [e for e in ev
          if LG.cruza_gap(gaps, e["ts"], LG.HORIZONTE_VALIDACAO) is None]
    if not ev:
        return None

    ts = s.index
    mid = s["mid"].to_numpy()
    n = len(mid)
    linhas = []
    for e in ev:
        i, lado = int(e["i"]), int(e["lado"])
        t0 = ts[i]

        # ── 60 s antes: inclinação, liquidez, agressão
        i_pre = int(ts.searchsorted(t0 - timedelta(seconds=JAN_PRE)))
        if i_pre >= i:
            continue
        pre = mid[i_pre:i + 1]
        slope = (pre[-1] - pre[0]) / JAN_PRE * 60.0     # pts por minuto
        # assinatura do sinal: inclinação A FAVOR da entrada (não do mercado)
        slope_favor = slope * lado
        # liquidez passiva média no lado que defendemos
        qdef = s["qbid0" if lado > 0 else "qask0"].to_numpy()[i_pre:i + 1]
        qop = s["qask0" if lado > 0 else "qbid0"].to_numpy()[i_pre:i + 1]
        liq_def = float(np.nanmean(qdef)) if len(qdef) else np.nan
        liq_op = float(np.nanmean(qop)) if len(qop) else np.nan
        # agressão acumulada na janela
        agr = s["agr_2s"].to_numpy()[i_pre:i + 1]

        # ── 240 s depois: MFE, MAE, resultado, tempo até o extremo
        i_fim = min(int(ts.searchsorted(t0 + timedelta(seconds=HORIZONTE))), n)
        mov = (mid[i:i_fim] - mid[i]) * lado
        if not len(mov):
            continue
        mfe = float(mov.max())
        mae = float(mov.min())
        i_mfe = int(np.argmax(mov))
        t_mfe = float((ts[i + i_mfe] - t0).total_seconds())

        ia = np.flatnonzero(mov >= ALVO)
        is_ = np.flatnonzero(mov <= -STOP)
        if len(ia) and (not len(is_) or ia[0] < is_[0]):
            res = "alvo"
        elif len(is_):
            res = "stop"
        else:
            res = "expirou"

        # regime: tendência no sentido da entrada
        if slope_favor > 30:
            regime = "a_favor"
        elif slope_favor < -30:
            regime = "contra"
        else:
            regime = "lateral"

        linhas.append({
            "dia": dia, "ts": t0, "lado": lado, "mid": float(mid[i]),
            "slope60": slope, "slope_favor": slope_favor,
            "liq_def": liq_def, "liq_op": liq_op,
            "liq_ratio": liq_def / liq_op if liq_op else np.nan,
            "agr_pre": float(np.nansum(agr)),
            "mfe": mfe, "mae": mae, "t_mfe": t_mfe, "res": res,
            "regime": regime,
        })
    return pd.DataFrame(linhas)


def _relata(df, SAIDA):
    # grava ANTES de plotar: se um gráfico quebrar, o dado já está a salvo
    df.to_json(SAIDA / "diagnostico_events.json", orient="records",
               date_format="iso")
    print(f"[cache] {len(df)} eventos -> diagnostico_events.json")
    out = []
    P = lambda x="": (out.append(x), print(x))[0]

    P("=" * 78)
    P("DIAGNÓSTICO DE MECANISMO — melhores vs piores")
    P("=" * 78)
    P(f"eventos válidos (sem gap na janela): {len(df)}")
    P(f"alvo {int((df['res']=='alvo').sum())} | "
      f"stop {int((df['res']=='stop').sum())} | "
      f"expirou {int((df['res']=='expirou').sum())}")

    # ═════════ 3. distribuição de MFE dos stops
    P("\n" + "=" * 78)
    P("3. MFE DOS EVENTOS QUE TERMINARAM EM STOP")
    P("   (a pergunta: eles andam a favor antes de voltar?)")
    P("=" * 78)
    st = df[df["res"] == "stop"]
    if len(st):
        P(f"n = {len(st)}")
        for lim in (10, 20, 25, 30, 35, 40, 50):
            k = int((st["mfe"] >= lim).sum())
            P(f"  chegaram a +{lim:>2} pts antes do stop: {k:>4} "
              f"({100*k/len(st):>5.1f}%)")
        P(f"\n  MFE mediano dos stops: {st['mfe'].median():+.1f} pts")
        P(f"  MFE médio dos stops:   {st['mfe'].mean():+.1f} pts")
        P(f"  p75 / p90:             {st['mfe'].quantile(.75):+.1f} / "
          f"{st['mfe'].quantile(.90):+.1f}")
        P(f"\n  tempo até o MFE (mediana): {st['t_mfe'].median():.0f} s")
        P("  -> se a mediana de MFE for alta, o problema é SAÍDA, não direção")

    # ═════════ 1. stops por regime
    P("\n" + "=" * 78)
    P("1. TAXA DE ACERTO POR REGIME (tendência nos 60 s antes)")
    P("   (a pergunta: a exaustão dispara no respiro de uma tendência?)")
    P("=" * 78)
    P(f"{'regime':<12}{'n':>6}{'alvo%':>8}{'stop%':>8}{'mfe med':>10}"
      f"{'mae med':>10}")
    P("-" * 78)
    for reg in ("a_favor", "lateral", "contra"):
        g = df[df["regime"] == reg]
        if not len(g):
            continue
        P(f"{reg:<12}{len(g):>6}"
          f"{100*(g['res']=='alvo').mean():>7.1f}%"
          f"{100*(g['res']=='stop').mean():>7.1f}%"
          f"{g['mfe'].median():>+10.1f}{g['mae'].median():>+10.1f}")

    # ═════════ 2. o que difere antes
    P("\n" + "=" * 78)
    P("2. O QUE DIFERE NOS 60 s ANTES — melhores vs piores")
    P("=" * 78)
    top = df.nlargest(10, "mfe")
    bot = df[df["res"] == "stop"].nsmallest(10, "mfe")
    P(f"{'métrica':<20}{'melhores':>14}{'piores':>14}{'dif':>12}")
    P("-" * 78)
    for col, rot in (("slope_favor", "inclinação a favor"),
                     ("liq_def", "liquidez defendida"),
                     ("liq_op", "liquidez oposta"),
                     ("liq_ratio", "razão liq def/op"),
                     ("agr_pre", "agressão 60 s (contr)"),
                     ("mfe", "MFE"), ("mae", "MAE")):
        a = top[col].mean()
        b = bot[col].mean()
        P(f"{rot:<20}{a:>14.1f}{b:>14.1f}{a-b:>+12.1f}")

    # ═════════ gráficos
    # (a) MFE dos stops
    fig, ax = plt.subplots(figsize=(11, 5))
    ax.hist(st["mfe"], bins=40, color="#d1242f", alpha=0.8, edgecolor="white")
    for lim, cor in ((20, "#d29922"), (35, "#2da44e")):
        ax.axvline(lim, color=cor, ls="--", lw=1.4, label=f"+{lim} pts")
    ax.set_xlabel("MFE — máximo a favor antes de bater o stop (pts)", fontsize=10)
    ax.set_ylabel("nº de eventos", fontsize=10)
    ax.set_title(f"MFE dos {len(st)} eventos que terminaram em stop −25 pts\n"
                 f"mediana {st['mfe'].median():+.1f} pts · "
                 f"{100*(st['mfe']>=20).mean():.0f}% passaram de +20 antes de voltar",
                 fontsize=11)
    ax.legend(fontsize=9)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    fig.savefig(SAIDA / "diagnostico_mfe.png", dpi=120, facecolor="white")
    plt.close(fig)

    # (b) regime
    fig, ax = plt.subplots(figsize=(9, 5))
    regs = [r for r in ("a_favor", "lateral", "contra")
            if (df["regime"] == r).any()]
    vals = [100 * (df[df["regime"] == r]["res"] == "alvo").mean() for r in regs]
    ns = [int((df["regime"] == r).sum()) for r in regs]
    bars = ax.bar([f"{r}\n(n={n})" for r, n in zip(regs, ns)], vals,
                  color=["#2da44e", "#8b949e", "#d1242f"])
    ax.axhline(100 * (df["res"] == "alvo").mean(), color="#0969da", ls="--",
               lw=1.2, label=f"média geral "
                             f"{100*(df['res']=='alvo').mean():.1f}%")
    ax.set_ylabel("% que atingiu o alvo (+50)", fontsize=10)
    ax.set_xlabel("regime nos 60 s antes do disparo", fontsize=10)
    ax.set_title("Taxa de acerto da Exaustão v2 por regime de tendência\n"
                 "(a favor = preço vinha no sentido da entrada)", fontsize=11)
    ax.legend(fontsize=9)
    for b, v in zip(bars, vals):
        ax.text(b.get_x() + b.get_width()/2, v + 1, f"{v:.1f}%",
                ha="center", fontsize=9)
    ax.grid(alpha=0.25, axis="y")
    fig.tight_layout()
    fig.savefig(SAIDA / "diagnostico_regime.png", dpi=120, facecolor="white")
    plt.close(fig)

    # (c) o que difere antes
    fig, eixos = plt.subplots(1, 3, figsize=(15, 4.6))
    for ax, col, rot, uni in zip(
            eixos,
            ("slope_favor", "liq_ratio", "agr_pre"),
            ("inclinação 60 s a favor", "liquidez def/oposta", "agressão 60 s"),
            ("pts/min", "razão", "contratos")):
        a = top[col].dropna()
        b = bot[col].dropna()
        if len(a) and len(b):
            # `labels=` foi removido no matplotlib 3.9 e virou `tick_labels`.
            # Este é o mesmo gráfico do `diagnostico_pre.png` já gerado: barras
            # de média, que leem melhor com n=10 por grupo do que um boxplot.
            ax.bar([f"melhores\n(n={len(a)})", f"piores\n(n={len(b)})"],
                   [a.mean(), b.mean()],
                   color=["#2da44e", "#d1242f"])
            ax.set_title(rot, fontsize=10)
            ax.set_ylabel(uni, fontsize=9)
            ax.grid(alpha=0.25, axis="y")
    fig.suptitle("O que difere nos 60 s antes do disparo — top 10 MFE vs piores "
                 "stops", fontsize=12)
    fig.tight_layout()
    fig.savefig(SAIDA / "diagnostico_pre.png", dpi=120, facecolor="white")
    plt.close(fig)

    (SAIDA / "diagnostico.txt").write_text("\n".join(out))
    print(f"\n{SAIDA}")

    return 0


def main() -> int:
    cache = SAIDA / "diagnostico_events.json"
    cur = None
    partes = []
    if cache.exists() and "--reusar" in sys.argv:
        df = pd.read_json(cache)
        df["ts"] = pd.to_datetime(df["ts"])
        print(f"reusando {cache} ({len(df)} eventos)")
        return _relata(df, SAIDA)
    cur = M.conecta().cursor()
    for dia in ("2026-11-23", "2026-11-24", "2026-11-25", "2026-11-26"):
        print(f"{dia}…", flush=True)
        d = monta(cur, dia)
        if d is not None:
            partes.append(d)
            print(f"  {len(d)} eventos", flush=True)
    if not partes:
        print("nada")
        return 1
    df = pd.concat(partes, ignore_index=True)
    SAIDA.mkdir(parents=True, exist_ok=True)

    return _relata(df, SAIDA)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
