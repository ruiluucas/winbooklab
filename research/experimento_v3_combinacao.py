#!/usr/bin/env python3
"""experimento_v3_combinacao.py — combinação pernada fraca + tarde + passiva.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/experimento_v3_combinacao.py --dias 2026-11-23,2026-11-24,2026-11-25,2026-11-26

═══════════════════════════════════════════════════════════════════════════
 HIPÓTESE POST-HOC — LEIA ANTES DE QUALQUER NÚMERO
═══════════════════════════════════════════════════════════════════════════
 Os dois filtros deste experimento — `pernada fraca` e `tarde (12:00–16:00)` —
 foram escolhidos DEPOIS de olhar a tabela da v3 NOS MESMOS 4 DIAS que este
 script usa.

 Isso significa que os números aqui NÃO são uma validação. São a
 QUANTIFICAÇÃO DE UMA HIPÓTESE CANDIDATA. O risco de overfitting é alto e
 conhecido: de 8 recortes da v3 (2 de estrutura, 2 de horário, 3 de força),
 eu escolhi os 2 melhores. Com 8 tentativas, o melhor resultado por acaso já
 seria bom.

 O uso legítimo deste número é:
   1. fixar a hipótese ANTES de ver pregões novos
   2. medir nos pregões seguintes, que não foram usados na escolha
   3. descartar se não replicar

 O uso ILEGÍTIMO (que já nos mordeu duas vezes):
   - tratar como edge confirmado
   - promovê-lo para `core/`
   - citar o +X pts sem o contexto de que foi escolhido a posteriori

═══════════════════════════════════════════════════════════════════════════
 O QUE ESTE EXPERIMENTO ADICIONA À v3
═══════════════════════════════════════════════════════════════════════════
 A v3 mediu as alavancas ISOLADAS. Esta testa a COMBINAÇÃO, que nunca foi
 medida: filtro de contexto (2 eixos) SOBRE execução passiva (custo 2,5).

 Combinações comparadas lado a lado:
   A) passiva, todos os eventos          — referência
   B) passiva + tarde
   C) passiva + pernada fraca
   D) passiva + tarde + pernada fraca    — a hipótese candidata
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from datetime import timedelta

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_v2_microestrutura as M          # noqa: E402
import experimento_v3_exaustao as V3         # noqa: E402

CUSTO_PASSIVO = 2.5
JANELA_FILL = 5
ALVO, STOP, HORIZONTE = 50.0, 25.0, 240
N_CONTROLE = 30
SEMENTE = 20261126


def carrega_quotes(cur, dia: str) -> pd.DataFrame:
    """Ticks com bid/ask para o modelo de fila (ver V3.carrega_ticks_com_quote)."""
    return V3.carrega_ticks_com_quote(cur, dia)


def mede_desde(s, i0, preco, lado, alvo=ALVO, stop=STOP, horiz=HORIZONTE):
    return V3.mede_desde(s, i0, preco, lado, alvo, stop, horiz)


def controle_horario_passivo(s, quotes, ts0, lado, rng, n=N_CONTROLE):
    """Controle pareado por horário, EXECUTADO DO MESMO JEITO (passivo).

    Comparar evento-passivo contra controle-ativo mediria a execução, não o
    gatilho. Aqui o controle também tenta fill na fila, na mesma janela.
    """
    vals = []
    for _ in range(n):
        t = ts0 + timedelta(seconds=rng.randint(-120, 120))
        i = s.index.searchsorted(t)
        if i >= len(s):
            continue
        f = V3.simula_passiva(s, i, lado, JANELA_FILL, ticks=quotes)
        if f is None:
            vals.append(0.0)          # não preencheu: resultado zero
            continue
        px, i_f = f
        r = mede_desde(s, i_f, px, lado)
        if r is not None:
            vals.append(r)
    return float(np.mean(vals)) if vals else np.nan


def controle_drift_passivo(s, quotes, lado, rng, n=20):
    vals = []
    for _ in range(n):
        i = rng.randrange(len(s))
        f = V3.simula_passiva(s, i, lado, JANELA_FILL, ticks=quotes)
        if f is None:
            vals.append(0.0)
            continue
        px, i_f = f
        r = mede_desde(s, i_f, px, lado)
        if r is not None:
            vals.append(r)
    return float(np.mean(vals)) if vals else np.nan


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="2026-11-23,2026-11-24,2026-11-25,2026-11-26")
    ap.add_argument("--hora-ini", default="09:00")
    ap.add_argument("--hora-fim", default="16:10")
    a = ap.parse_args()
    dias = [d.strip() for d in a.dias.split(",") if d.strip()]
    rng = random.Random(SEMENTE)

    print("=" * 82)
    print("v3 FINAL — COMBINAÇÃO: PERNADA FRACA + TARDE + EXECUÇÃO PASSIVA")
    print("=" * 82)
    print("  ⚠  HIPÓTESE POST-HOC: os filtros foram escolhidos APÓS ver a v3")
    print("     nos MESMOS 4 dias. Isto quantifica uma hipótese candidata,")
    print("     NÃO valida edge. Ver o cabeçalho do script.")
    print("=" * 82)

    cur = M.conecta().cursor()
    todos = []
    for dia in dias:
        tk = M.carrega_ticks(cur, dia)
        bk = M.carrega_book(cur, dia)
        if tk.empty or bk.empty:
            continue
        tk = M.recorta_buraco(tk, dia)
        bk = M.recorta_buraco(bk, dia)
        h0 = pd.Timestamp(f"{dia} {a.hora_ini}", tz=M.BRT)
        h1 = pd.Timestamp(f"{dia} {a.hora_fim}", tz=M.BRT)
        tk = tk[(tk["ts"] >= h0) & (tk["ts"] < h1)]
        bk = bk[(bk["ts"] >= h0) & (bk["ts"] < h1)]
        if tk.empty or bk.empty:
            continue

        quotes = carrega_quotes(cur, dia)
        quotes = M.recorta_buraco(quotes, dia)
        quotes = quotes[(quotes["ts"] >= h0) & (quotes["ts"] < h1)]

        s = M.monta_sensores(tk, M.pivot_book(bk))
        poc, vah, val = M.estruturas(tk)
        vwap = float(s["vwap"].dropna().iloc[-1]) if s["vwap"].notna().any() else poc

        ev = M.gatilho_exaustao(s)
        ev = M.trava_espacial(sorted(ev, key=lambda x: x["ts"]))
        if not ev:
            print(f"\n{dia}: nenhum evento")
            continue

        ctx = V3.cortes_contexto(s, ev, poc, vah, val, vwap)
        # `cortes_contexto` reconstrói o DataFrame e perde a chave `dia`;
        # recoloca antes de tudo que agrupa por dia.
        ctx["dia"] = dia
        print(f"\n{dia}: {len(ev)} eventos | POC {poc:,.0f} VAH {vah:,.0f} "
              f"VAL {val:,.0f}")

        linhas = []
        for _, e in ctx.iterrows():
            i, lado = int(e["i"]), int(e["lado"])
            f = V3.simula_passiva(s, i, lado, JANELA_FILL, ticks=quotes)
            if f is None:
                linhas.append({**e.to_dict(), "fill": 0, "ret": np.nan,
                               "ctrl": np.nan, "drift": np.nan})
                continue
            px, i_f = f
            r = mede_desde(s, i_f, px, lado)
            if r is None:
                continue
            linhas.append({**e.to_dict(), "fill": 1, "ret": r,
                           "ctrl": controle_horario_passivo(
                               s, quotes, e["ts"], lado, rng),
                           "drift": controle_drift_passivo(
                               s, quotes, lado, rng)})
        todos += linhas
        print(f"  avaliados: {len(linhas)}")

    if not todos:
        print("\nnenhum evento")
        return 1

    df = pd.DataFrame(todos)
    df["tarde"] = df["hora"] >= 12
    df["fraca"] = df["forca"] == "fraca"

    combos = [
        ("A) passiva, todos", df),
        ("B) passiva + tarde", df[df["tarde"]]),
        ("C) passiva + pernada fraca", df[df["fraca"]]),
        ("D) passiva + tarde + fraca", df[df["tarde"] & df["fraca"]]),
    ]

    # ══════════════ consolidado
    print("\n" + "=" * 82)
    print("CONSOLIDADO (4 dias) — custo passivo 2,5 pts")
    print("=" * 82)
    print(f"{'combinação':<30}{'n':>5}{'fills':>7}{'fill%':>7}{'acerto':>8}"
          f"{'bruto':>9}{'líq':>8}{'ctrl':>8}{'ALPHA':>8}")
    print("-" * 82)
    for nome, sub in combos:
        fe = sub.dropna(subset=["ret"])
        n, fills = len(sub), len(fe)
        if fills == 0:
            print(f"{nome:<30}{n:>5}{0:>7}{'—':>7}  sem fills")
            continue
        r = fe["ret"].to_numpy()
        c = fe["ctrl"].dropna().to_numpy()
        alpha = r.mean() - c.mean() if len(c) else np.nan
        print(f"{nome:<30}{n:>5}{fills:>7}{100*fills/n:>6.1f}%"
              f"{(r > 0).mean()*100:>7.1f}%{r.mean():>+9.2f}"
              f"{r.mean()-CUSTO_PASSIVO:>+8.2f}"
              f"{c.mean() if len(c) else np.nan:>+8.2f}{alpha:>+8.2f}")

    # ══════════════ dia a dia
    print("\n" + "=" * 82)
    print("DIA A DIA — 4 de 4 positivos, ou depende de 1 dia?")
    print("=" * 82)
    print(f"{'combinação':<30}{'dia':<8}{'n':>5}{'fills':>7}{'bruto':>9}"
          f"{'líq':>8}{'ALPHA':>8}{'drift':>8}")
    print("-" * 82)
    for nome, sub in combos:
        for dia in sorted(sub["dia"].unique()):
            d = sub[sub["dia"] == dia].dropna(subset=["ret"])
            if len(d) < 3:
                continue
            r = d["ret"].to_numpy()
            c = d["ctrl"].dropna().to_numpy()
            dr = d["drift"].dropna().to_numpy()
            alpha = r.mean() - c.mean() if len(c) else np.nan
            adrift = r.mean() - dr.mean() if len(dr) else np.nan
            print(f"{nome:<30}{dia[-5:]:<8}{len(d):>5}"
                  f"{int(d['fill'].sum()):>7}{r.mean():>+9.2f}"
                  f"{r.mean()-CUSTO_PASSIVO:>+8.2f}{alpha:>+8.2f}"
                  f"{adrift:>+8.2f}")
        print("-" * 82)

    # ══════════════ veredito de robustez
    print("\n" + "=" * 82)
    print("ROBUSTEZ — quantos dias positivos?")
    print("=" * 82)
    for nome, sub in combos:
        dias_pos = 0
        dias_tot = 0
        for dia in sorted(sub["dia"].unique()):
            d = sub[sub["dia"] == dia].dropna(subset=["ret"])
            if len(d) < 3:
                continue
            dias_tot += 1
            if d["ret"].mean() - CUSTO_PASSIVO > 0:
                dias_pos += 1
        marca = ""
        if dias_tot:
            if dias_pos == dias_tot:
                marca = "  ← 4/4, robusto"
            elif dias_pos <= 1:
                marca = "  ← depende de 1 dia"
            elif dias_pos <= 2:
                marca = "  ← depende de 2 dias"
        print(f"  {nome:<30}{dias_pos}/{dias_tot} dias positivos{marca}")

    print("\n" + "=" * 82)
    print("LEMBRETE")
    print("=" * 82)
    print("  Filtros escolhidos a posteriori nos MESMOS dias. O número de D não")
    print("  é validação — é a hipótese fixada para os próximos pregões.")
    print("  core/ congelado. Nada foi promovido.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
