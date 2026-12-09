#!/usr/bin/env python3
"""limpeza_gap.py — detector automático de lacunas + re-medição honesta.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/limpeza_gap.py --dias 2026-11-23,2026-11-24,2026-11-25,2026-11-26

═══════════════════════════════════════════════════════════════════════════
 POR QUE ESTE SCRIPT EXISTE
═══════════════════════════════════════════════════════════════════════════
 A v2 e a v3 mediram retorno sobre o mid bruto, com uma lista `BURACOS`
 escrita à mão que tinha 2 intervalos. O dia 26/11 tem 5 lacunas. Resultado:
 eventos com "MFE +635" classificados como stop, porque a janela de medição
 atravessava minutos sem coleta e o salto de preço era, na verdade, o
 intervalo vazio.

 DIAGNÓSTICO DO RUI, que corrigiu o rumo: salto pequeno de preço é mercado e
 pode ser sinal; o que não pode é o relógio andar sem dado. Portanto o
 critério de invalidação é TEMPO, não magnitude de preço.

     gap = Δt entre observações consecutivas > GAP_ALERTA_S

 E ainda: 10 s de quarentena após cada retomada, porque a reconexão do book
 pode trazer snapshots de transição.

 REGRA DE INVALIDAÇÃO
   Um evento (ou controle pareado) é INVÁLIDO se a janela de medição
   [t_evento, t_evento + horizonte] contiver qualquer gap.
   horizonte = 240 s (barreira da v2) ou 180 s (janela de MFE).
   Usamos 240 s porque é o maior — mais conservador.

   Não se ajusta o evento para começar depois do gap: a barreira "+50 antes
   de −25" mede a ordem dos acontecimentos, e com um buraco no meio não há
   ordem observável. O evento morre, não se recicla.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import sys
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_v2_microestrutura as M       # noqa: E402
import experimento_v3_exaustao as V3      # noqa: E402

GAP_ALERTA_S = 3.0
QUARENTENA_S = 10.0
HORIZONTE_VALIDACAO = 240.0   # maior horizonte usado (v2 barreira)
# CUSTO VEM DO DOMÍNIO (08/12/2026 — era 7,50 literal)
# Retorno medido como deslocamento de preço, sem cruzar o book -> round-trip
# inteiro (10,06). O literal 7,50 cobrava 2,56 a menos.
from winbookcore.dominio.parametros import CUSTO as CUSTO_ATIVO  # noqa: E402
CUSTO_PASSIVO = 2.5
N_CONTROLE = 30
SEMENTE = 20261126
SAIDA = Path(__file__).resolve().parent / "visual_v3"


# ═══════════════════════════════════════════════ detecção de gap
def detecta_gaps(s: pd.DataFrame):
    """Lacunas temporais nas observações. Retorna lista de dicts.

    Um `gap` aqui é ausência de dado, não movimento de preço. Os dois
    produzem "salto no mid" e só o relógio distingue.
    """
    ts = s.index.to_series()
    dt = ts.diff().dt.total_seconds()
    gaps = []
    for i in np.flatnonzero(dt.to_numpy() > GAP_ALERTA_S):
        ini = ts.iloc[i - 1] if i > 0 else ts.iloc[i]
        fim = ts.iloc[i]
        dur = float((fim - ini).total_seconds())
        gaps.append({
            "ini": ini, "fim": fim, "dur": dur,
            # quarentena: nada é confiável até 10 s depois da retomada
            "fim_quarentena": fim + timedelta(seconds=QUARENTENA_S),
        })
    return gaps


def cruza_gap(gaps, t0: pd.Timestamp, horizonte_s: float) -> dict | None:
    """A janela [t0, t0+h] toca alguma lacuna? Devolve o gap ou None."""
    t1 = t0 + timedelta(seconds=horizonte_s)
    for g in gaps:
        # sobreposição de [t0,t1] com [gap.ini, gap.fim_quarentena]
        if t0 <= g["fim_quarentena"] and t1 >= g["ini"]:
            return g
    return None


# ═══════════════════════════════════════════════ medição
def mede_ativos(s, i0, lado):
    return M.mede(s, i0, lado, None, None)


def controle_horario(s, ts0, lado, rng, gaps):
    vals = []
    for _ in range(N_CONTROLE):
        t = ts0 + timedelta(seconds=rng.randint(-120, 120))
        if cruza_gap(gaps, t, HORIZONTE_VALIDACAO):
            continue
        i = s.index.searchsorted(t)
        if i >= len(s):
            continue
        v = mede_ativos(s, i, lado)
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else np.nan


def controle_drift(s, lado, rng, gaps, n=20):
    vals = []
    tentativas = 0
    while len(vals) < n and tentativas < n * 20:
        tentativas += 1
        i = rng.randrange(len(s))
        if cruza_gap(gaps, s.index[i], HORIZONTE_VALIDACAO):
            continue
        v = mede_ativos(s, i, lado)
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else np.nan


def mede_dia(cur, dia: str, verbose=True):
    tk = M.carrega_ticks(cur, dia)
    bk = M.carrega_book(cur, dia)
    if tk.empty or bk.empty:
        return None
    # ── ATENÇÃO: aqui NÃO se aplica mais o BURACOS manual.
    # `recorta_buraco` existe, mas o detector automático o substitui.
    s = M.monta_sensores(tk, M.pivot_book(bk))
    gaps = detecta_gaps(s)

    quotes = None
    try:
        quotes = V3.carrega_ticks_com_quote(cur, dia)
    except Exception:
        quotes = None

    ev = M.trava_espacial(sorted(M.gatilho_exaustao(s), key=lambda x: x["ts"]))
    if not ev:
        return {"dia": dia, "eventos": [], "gaps": gaps, "s": s}

    rng = random.Random(SEMENTE)
    linhas = []
    descartados = []
    for e in ev:
        i, lado, ts0 = int(e["i"]), int(e["lado"]), e["ts"]
        g = cruza_gap(gaps, ts0, HORIZONTE_VALIDACAO)
        if g is not None:
            descartados.append({"ts": ts0, "gap_dur": g["dur"],
                                "gap_ini": g["ini"]})
            continue
        r = mede_ativos(s, i, lado)
        if r is None:
            continue
        row = {"ts": ts0, "lado": lado, "i": i, "ret": r,
               "ctrl": controle_horario(s, ts0, lado, rng, gaps),
               "drift": controle_drift(s, lado, rng, gaps),
               "hora": ts0.hour, "dia": dia}

        # execução passiva, só se a janela de fill também estiver limpa
        if quotes is not None and not cruza_gap(gaps, ts0, 5.0):
            f = V3.simula_passiva(s, i, lado, 5, ticks=quotes)
            if f is not None:
                px, i_f = f
                row["pass"] = V3.mede_desde(s, i_f, px, lado, 50.0, 25.0, 240)
                row["fill"] = 1
            else:
                row["pass"] = np.nan
                row["fill"] = 0
        else:
            row["pass"] = np.nan
            row["fill"] = 0

        # força da pernada (5 min antes) — mesmo critério da v3
        i0 = max(0, i - 300)
        janela = s["mid"].iloc[i0:i + 1]
        row["esticada"] = float(janela.max() - janela.min()) if len(janela) else 0.0
        linhas.append(row)

    if verbose:
        print(f"  eventos gerados: {len(ev)} | descartados por gap: "
              f"{len(descartados)} | válidos: {len(linhas)}")
    return {"dia": dia, "eventos": linhas, "gaps": gaps, "s": s,
            "descartados": descartados}


def main() -> int:  # noqa: PLR0915
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="2026-11-23,2026-11-24,2026-11-25,2026-11-26")
    a = ap.parse_args()
    dias = [d.strip() for d in a.dias.split(",") if d.strip()]
    cur = M.conecta().cursor()

    print("=" * 84)
    print(f"DETECTOR DE GAP AUTOMÁTICO — Δt > {GAP_ALERTA_S}s | "
          f"quarentena {QUARENTENA_S:.0f}s")
    print("=" * 84)

    resultados, todos_gaps = {}, []
    for dia in dias:
        print(f"\n{dia}")
        r = mede_dia(cur, dia)
        if r is None:
            print("  sem dados")
            continue
        resultados[dia] = r
        g = r["gaps"]
        todos_gaps += [dict(dia=dia, **x) for x in g]
        print(f"  gaps detectados: {len(g)}")
        for x in g:
            print(f"    {x['ini']:%H:%M:%S} → {x['fim']:%H:%M:%S}  "
                  f"{x['dur']:>8.1f}s")

    # ── inventário de gaps
    print("\n" + "=" * 84)
    print("INVENTÁRIO DE LACUNAS")
    print("=" * 84)
    print(f"{'dia':<12}{'início':>10}{'fim':>10}{'duração':>10}{'quarentena até':>16}")
    print("-" * 84)
    for g in sorted(todos_gaps, key=lambda x: (x["dia"], x["ini"])):
        print(f"{g['dia']:<12}{g['ini']:%H:%M:%S}{g['fim']:>10%H:%M:%S}"
              f"{g['dur']:>9.1f}s{g['fim_quarentena']:>16%H:%M:%S}")
    print(f"\n  total: {len(todos_gaps)} lacunas | "
          f"soma {sum(g['dur'] for g in todos_gaps):.0f}s "
          f"({sum(g['dur'] for g in todos_gaps)/60:.1f} min)")

    # ── descartes
    print("\n" + "=" * 84)
    print("EVENTOS DESCARTADOS POR CRUZAR GAP")
    print("=" * 84)
    print(f"{'dia':<12}{'gerados':>10}{'descartados':>13}{'válidos':>10}"
          f"{'% descarte':>12}")
    print("-" * 84)
    tot_g = tot_d = tot_v = 0
    for dia, r in resultados.items():
        ng = len(r.get("descartados", [])) + len(r["eventos"])
        nd = len(r.get("descartados", []))
        nv = len(r["eventos"])
        tot_g += ng
        tot_d += nd
        tot_v += nv
        pct = 100 * nd / ng if ng else 0
        print(f"{dia:<12}{ng:>10}{nd:>13}{nv:>10}{pct:>11.1f}%")
    print("-" * 84)
    print(f"{'TOTAL':<12}{tot_g:>10}{tot_d:>13}{tot_v:>10}"
          f"{100*tot_d/tot_g if tot_g else 0:>11.1f}%")

    # ── re-medição
    linhas = [x for r in resultados.values() for x in r["eventos"]]
    if not linhas:
        print("\nnenhum evento válido")
        return 1
    df = pd.DataFrame(linhas)

    print("\n" + "=" * 84)
    print("RE-MEDIÇÃO HONESTA — EXAUSTÃO v2 (janelas sem gap)")
    print("=" * 84)
    print(f"{'métrica':<30}{'n':>7}{'acerto':>9}{'bruto':>10}{'líquido':>11}"
          f"{'ctrl':>9}{'ALPHA':>9}{'t':>7}")
    print("-" * 84)

    def linha(nome, r, c, custo):
        r = np.asarray(r, float)
        c = np.asarray(c, float)
        c = c[np.isfinite(c)]
        alpha = r.mean() - c.mean() if len(c) else np.nan
        if len(c) > 2 and c.std() > 0:
            t = alpha / (c.std() / np.sqrt(len(c)))
        else:
            t = np.nan
        print(f"{nome:<30}{len(r):>7}{(r>0).mean()*100:>8.1f}%"
              f"{r.mean():>+10.2f}{r.mean()-custo:>+11.2f}"
              f"{c.mean() if len(c) else np.nan:>+9.2f}{alpha:>+9.2f}"
              f"{t:>+7.2f}")
        return alpha

    linha("ativa (custo 7,5)", df["ret"], df["ctrl"], CUSTO_ATIVO)
    dp = df.dropna(subset=["pass"])
    if len(dp):
        linha("passiva (custo 2,5)", dp["pass"], dp["ctrl"], CUSTO_PASSIVO)

    print("\n  por dia:")
    print(f"  {'dia':<12}{'n':>6}{'bruto':>10}{'líq ativo':>12}{'ALPHA':>9}")
    print("  " + "-" * 50)
    dias_pos = 0
    for dia in sorted(df["dia"].unique()):
        d = df[df["dia"] == dia]
        c = d["ctrl"].dropna().to_numpy()
        alpha = d["ret"].mean() - c.mean() if len(c) else np.nan
        if d["ret"].mean() - CUSTO_ATIVO > 0:
            dias_pos += 1
        print(f"  {dia:<12}{len(d):>6}{d['ret'].mean():>+10.2f}"
              f"{d['ret'].mean()-CUSTO_ATIVO:>+12.2f}{alpha:>+9.2f}")
    print(f"\n  dias positivos (ativo): {dias_pos}/{df['dia'].nunique()}")

    print("\n  por dia, PASSIVA:")
    print(f"  {'dia':<12}{'n':>6}{'fill':>6}{'bruto':>10}{'líq 2,5':>11}"
          f"{'ALPHA':>9}")
    print("  " + "-" * 56)
    dias_pos_p = 0
    for dia in sorted(df["dia"].unique()):
        d = df[(df["dia"] == dia)].dropna(subset=["pass"])
        if not len(d):
            continue
        c = df[(df["dia"] == dia)]["ctrl"].dropna().to_numpy()
        alpha = d["pass"].mean() - c.mean() if len(c) else np.nan
        if d["pass"].mean() - CUSTO_PASSIVO > 0:
            dias_pos_p += 1
        print(f"  {dia:<12}{len(d):>6}{int(d['fill'].sum()):>6}"
              f"{d['pass'].mean():>+10.2f}"
              f"{d['pass'].mean()-CUSTO_PASSIVO:>+11.2f}{alpha:>+9.2f}")
    print(f"\n  dias positivos (passiva): {dias_pos_p}/{df['dia'].nunique()}")

    # ── comparação com o número antigo
    print("\n" + "=" * 84)
    print("ANTES vs DEPOIS DA LIMPEZA")
    print("=" * 84)
    print("  ANTES (v2/v3, BURACOS manual incompleto):")
    print("    exaustão ativa ... n=735  bruto +2,96  líquido −4,54  alpha +3,75")
    print(f"  DEPOIS (gap automático):")
    print(f"    exaustão ativa ... n={len(df)}  bruto {df['ret'].mean():+.2f}  "
          f"líquido {df['ret'].mean()-CUSTO_ATIVO:+.2f}")

    # ── salvar
    SAIDA.mkdir(parents=True, exist_ok=True)
    out = {
        "gerado": pd.Timestamp.now().isoformat(timespec="seconds"),
        "gap_alerta_s": GAP_ALERTA_S,
        "quarentena_s": QUARENTENA_S,
        "gaps": [{k: (str(v) if isinstance(v, pd.Timestamp) else v)
                  for k, v in g.items()} for g in todos_gaps],
        "descartes": {d: len(r.get("descartados", []))
                      for d, r in resultados.items()},
        "eventos_validos": {d: len(r["eventos"]) for d, r in resultados.items()},
    }
    (SAIDA / "gaps.json").write_text(json.dumps(out, indent=1, default=str))
    df.drop(columns=["i"]).to_json(SAIDA / "eventos_validos.json",
                                   orient="records", date_format="iso")
    print(f"\n  gaps.json + eventos_validos.json em {SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
