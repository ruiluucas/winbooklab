"""Escala temporal e espacial da Exaustão v2 — 08/12 (08/12/2026).

A PERGUNTA

    O A/B provou que o edge bruto existe (~+4 pts/op) e que o custo (5,06)
    come tudo. Mas ele usava a geometria CONGELADA 50/25/240s, com o stop a
    25 pts — 5 ticks. O controle aleatório mostrou mediana -25,00: isso é o
    ruído normal de 4 minutos do WIN estopando a operação antes de o edge se
    desenvolver.

    Este script testa se o sinal ESCALA quando o stop sai de dentro do ruído —
    alvos de 100 a 250 pts, horizontes de 10 a 30 min, custo cheio de 5,06.

O QUE ELE NÃO FAZ

    Não escolhe a melhor célula como "a configuração". Uma grade de 5 geometrias
    x 2 variantes x 3 cooldowns = 30 células sobre UM dia é receita de
    overfitting. O que se reporta é:
        - quantas células fecham positivas (de quantas)
        - se o sinal é MONOTÔNICO (melhora suave) ou aleatório (pula)
        - o alpha contra entradas aleatórias NA MESMA GEOMETRIA

    Monotonicidade é o que separa sinal de sorte. Um pico isolado é ruído.

GEOMETRIAS

    alvo / stop / horizonte
     50 /  25 /  240 s   (baseline congelado)
    100 /  50 /  600 s
    150 /  75 /  900 s
    200 / 100 / 1800 s
    250 / 100 / 1800 s   (payoff 2,5:1)

OVER_TRADING

    `COOLDOWN_S` 180 -> 600 s e `COOLDOWN_FAIXA` 35 -> 80 pts: bloqueia novo
    disparo na MESMA região de preço por mais tempo. A hipótese é que boa parte
    dos 351 trades é repetição na mesma zona — cada repetição paga 5,06.

USO
    DSN='...' python research/escala_horizonte_v2.py
"""
from __future__ import annotations

import datetime
import os
import random
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

DIA_PADRAO = "2026-12-08"
CUSTO = float(CUSTO_SEM_SPREAD)
SEMENTE = 20261208
N_ALEATORIO = 3000

GEOMETRIAS = [
    (50, 25, 240),
    (100, 50, 600),
    (150, 75, 900),
    (200, 100, 1800),
    (250, 100, 1800),
]

COOLDOWNS = [
    (180.0, 35.0, "180s/35pt (atual)"),
    (600.0, 35.0, "600s/35pt"),
    (600.0, 80.0, "600s/80pt"),
]


# ══════════════════════════════════════════ medição com horizonte parametrizado
def mede_h(precos, i0: int, direcao: int, alvo: float, stop: float,
           horizonte_s: int) -> tuple[float, int] | None:
    """`mede()` com geometria parametrizada. Devolve (bruto, i_saida).

    Reimplementa a barreira de `mede()` para variar horizonte — a função do
    motor lê `HORIZONTE_S` do módulo, não de parâmetro. A lógica é a MESMA:
    recorte por `searchsorted`, primeira barreira tocada vence, `mov[-1]` se
    nenhuma. Ver `mede()` em `motor_v2_microestrutura.py:536`.
    """
    if i0 >= len(precos):
        return None
    ts = precos.index
    t0 = ts[i0]
    p0 = float(precos["mid"].iloc[i0])
    fim = t0 + datetime.timedelta(seconds=horizonte_s)
    i_fim = ts.searchsorted(fim, side="right")
    if i_fim <= i0:
        return (0.0, i0)
    mov = (precos["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    ia = np.flatnonzero(mov >= alvo)
    is_ = np.flatnonzero(mov <= -stop)
    k_a = int(ia[0]) if len(ia) else None
    k_s = int(is_[0]) if len(is_) else None
    if k_a is not None and (k_s is None or k_a < k_s):
        return (float(alvo), i0 + k_a)
    if k_s is not None:
        return (float(-stop), i0 + k_s)
    return (float(mov[-1]), i_fim - 1)


def gatilho(s, variante: str) -> list[dict]:
    """Mesmo gatilho do A/B: 'cont' = código hoje, 'rev' = comentários."""
    ev: list[dict] = []
    armado = None
    agr_c = s["agr_2s_c"].to_numpy()
    agr_v = s["agr_2s_v"].to_numpy()

    for i in range(6, len(s)):
        if not np.isfinite(s["z_agressao"].iloc[i]):
            continue
        seca_compra = agr_c[i] < M.DESACELERA * agr_c[max(0, i - 5):i].max()
        seca_venda = agr_v[i] < M.DESACELERA * agr_v[max(0, i - 5):i].max()
        if armado is None:
            if seca_compra:
                armado = (i, "compra")
            elif seca_venda:
                armado = (i, "venda")
        if armado is None:
            continue

        i0, secou = armado
        r = s.iloc[i]
        c, v = agr_c[i], agr_v[i]
        lado_fila = -1 if secou == "compra" else 1
        fila = float(r["qask0"]) if lado_fila == -1 else float(r["qbid0"])
        fila0 = float(s["qask0"].iloc[i0]) if lado_fila == -1 \
            else float(s["qbid0"].iloc[i0])

        if variante == "cont":
            agride = (c > v) if secou == "compra" else (v > c)
            direcao = 1 if secou == "compra" else -1
        else:
            agride = (v > c) if secou == "compra" else (c > v)
            direcao = -1 if secou == "compra" else 1

        if fila > fila0 and agride:
            ev.append({"ts": s.index[i], "i": i, "mid": float(r["mid"]),
                       "direcao": direcao})
            armado = None
        elif (s.index[i] - s.index[i0]).total_seconds() > 300:
            armado = None
    return ev


def trava(ev: list[dict], cooldown_s: float, faixa: float) -> list[dict]:
    """`trava_espacial` com cooldown parametrizado."""
    saida, ultimos = [], []
    for e in ev:
        bloqueado = False
        for ts0, px0 in ultimos:
            if (e["ts"] - ts0).total_seconds() > cooldown_s:
                continue
            if abs(e["mid"] - px0) > M.COOLDOWN_AFROUXA:
                continue
            if abs(e["mid"] - px0) <= faixa:
                bloqueado = True
                break
        if bloqueado:
            continue
        saida.append(e)
        ultimos.append((e["ts"], e["mid"]))
        ultimos = [u for u in ultimos
                   if (e["ts"] - u[0]).total_seconds() <= cooldown_s]
    return saida


def mede_eventos(s, ev, alvo, stop, horizonte) -> list[dict]:
    """Uma posição por vez + geometria dada. Guarda o bruto e a direção."""
    out, ocupado_ate = [], None
    for e in ev:
        if ocupado_ate is not None and e["ts"] <= ocupado_ate:
            continue
        r = mede_h(s, e["i"], e["direcao"], alvo, stop, horizonte)
        if r is None:
            continue
        bruto, i_saida = r
        ocupado_ate = s.index[min(i_saida, len(s) - 1)]
        out.append({"bruto": bruto, "direcao": e["direcao"]})
    return out


def drift(s, alvo, stop, horizonte, n=N_ALEATORIO) -> dict:
    """Alpha de referência: entradas aleatórias na MESMA geometria."""
    rng = random.Random(SEMENTE)
    idx = list(range(len(s) - 1))
    out = {}
    for d, nome in ((1, "long"), (-1, "short")):
        vals = []
        for _ in range(n):
            r = mede_h(s, rng.choice(idx), d, alvo, stop, horizonte)
            if r is not None:
                vals.append(r[0])
        out[nome] = statistics.fmean(vals) if vals else 0.0
    return out


def resumo(tr: list[dict], dr: dict) -> dict:
    if not tr:
        return {"n": 0}
    br = [t["bruto"] for t in tr]
    base = statistics.fmean(
        dr["long"] if t["direcao"] > 0 else dr["short"] for t in tr)
    liq = [x - CUSTO for x in br]
    return {
        "n": len(tr),
        "bruto": statistics.fmean(br),
        "liq": statistics.fmean(liq),
        "total": sum(liq),
        "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq),
        "alpha": statistics.fmean(br) - base,
    }


def principal() -> int:
    import argparse

    ap = argparse.ArgumentParser(
        description="Grade de escala temporal da Exaustão v2 sobre UM pregão.")
    ap.add_argument("--data", default=DIA_PADRAO,
                    help=f"AAAA-MM-DD (padrão: {DIA_PADRAO})")
    ap.add_argument("--custos", type=str, default="total",
                    choices=("total", "bruto"),
                    help="'total' relata bruto E líquido (padrão); "
                         "'bruto' omite a linha líquida")
    a = ap.parse_args()
    dia = a.data

    print(f"carregando {dia}…", flush=True)
    cur = M.conecta().cursor()
    ticks = M.carrega_ticks(cur, dia)
    book = M.carrega_book(cur, dia)
    if ticks.empty:
        raise SystemExit(f"sem ticks para {dia} no banco")
    if book.empty or book["lado"].nunique() < 2:
        raise SystemExit("book sem os DOIS lados — ver test_book_mapeamento_lados")
    s = M.monta_sensores(ticks, M.pivot_book(book))
    print(f"  sensores {len(s):,} | custo {CUSTO:.2f} pts/op", flush=True)

    evs = {v: gatilho(s, v) for v in ("cont", "rev")}
    print(f"  eventos: cont={len(evs['cont'])} rev={len(evs['rev'])}", flush=True)

    positivas = total = 0
    for cooldown, faixa, rot_cd in COOLDOWNS:
        print()
        print("=" * 96)
        print(f"COOLDOWN  {rot_cd}")
        print("=" * 96)
        print(f"  {'variante':9s} {'alvo/stop/h':>16s} {'n':>5s} {'bruto':>8s}"
              f" {'liquid':>8s} {'acerto':>7s} {'alpha':>8s}")
        for variante in ("cont", "rev"):
            trav = trava(evs[variante], cooldown, faixa)
            for alvo, stop, hor in GEOMETRIAS:
                tr = mede_eventos(s, trav, alvo, stop, hor)
                dr = drift(s, alvo, stop, hor)
                r = resumo(tr, dr)
                total += 1
                if r["n"] and r["liq"] > 0:
                    positivas += 1
                if not r["n"]:
                    print(f"  {variante:9s} {alvo:>5.0f}/{stop:>3.0f}/{hor:<5d}"
                          f" {'0':>5s}")
                    continue
                print(f"  {variante:9s} {alvo:>5.0f}/{stop:>3.0f}/{hor:<5d}"
                      f" {r['n']:5d} {r['bruto']:+8.2f}"
                      + (f" {r['liq']:+8.2f}" if a.custos == "total" else "")
                      + f" {r['acerto']:6.1f}% {r['alpha']:+8.2f}")

    print()
    print("=" * 96)
    print(f"CÉLULAS POSITIVAS: {positivas} de {total}")
    print("=" * 96)
    print("  Monotonicidade importa mais que a contagem: se o resultado melhora")
    print("  suavemente com alvo/horizonte maiores, há sinal. Se pula de")
    print("  negativo a positivo e volta, é ruído de 30 células sobre UM dia.")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
