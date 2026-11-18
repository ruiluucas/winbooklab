"""Decompoe a divergencia do A9: qual componente explica 91 trades -> 13.

Mesma simulacao (alvo p60 / stop p30 / custo 7,5 / 1 posicao por vez / entrada
pela agressao de 30 s), trocando SO a definicao de ZONA:

    Z1  EXPANSIVA   (referencia: analise_a7.zonas_expansivas -> db.zonas_de,
                     densidade de TEMPO por preco, recalculada a cada 60 s)
    Z2  CORE 6000   (winbookcore.zonas_de sobre deque de JAN_MEMORIA=6000 mids,
                     densidade de CONTAGEM por preco)
    Z3  CORE DIA    (mesma funcao, mas sobre o dia inteiro: teto do que o core
                     poderia ver se a janela fosse o dia)

Se Z1 ~ 91 trades e Z2/Z3 colapsam, o culpado e a janela de zona, nao o zigzag.

Uso: /home/rui/Projetos/quant-lab/.venv/bin/python scripts/auditoria/decompoe.py 2026-11-16
"""
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
CORE = os.path.normpath(os.path.join(AQUI, "..", "..", "core", "python"))
sys.path.insert(0, CORE)
sys.path.insert(0, AQUI)

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import audita_a9_core as A  # noqa: E402
from winbookcore import estrategia as est  # noqa: E402

TICK = 5


def zonas_de_db(s, densidade=1.5, minimo=3):
    """db.zonas_de do win-estrategia: densidade de TEMPO por preco."""
    preco = np.round(s.mid.values / TICK).astype(int) * TICK
    dt = s.t.diff().dt.total_seconds().fillna(0).clip(upper=1.0).values
    tempo = pd.Series(dt).groupby(preco).sum()
    if not len(tempo):
        return []
    esperado = len(s) * 0.1 / len(tempo)
    forte = tempo[tempo > esperado * densidade].sort_index()
    zonas, atual = [], []
    for p in forte.index:
        if atual and p - atual[-1] > TICK * 2:
            zonas.append(atual)
            atual = []
        atual.append(p)
    if atual:
        zonas.append(atual)
    return [(min(z), max(z)) for z in zonas if len(z) >= minimo]


def simula(snaps, ticks, zonas_em, label):
    """A9 com a zona fornecida por `zonas_em(i)`. Entrada = decisao_entrada."""
    mids = [m for _, m in snaps]
    amps = est.zigzag(mids, est.FILTRO_ZIG)
    if len(amps) < est.PERNADAS_MIN:
        print(f"{label:26s} sem pernadas suficientes ({len(amps)})")
        return
    alvo, stop = est.pct(amps, 60), est.pct(amps, 30)

    j, janela, pos, pnls = 0, [], None, []
    for i, (ts, mid) in enumerate(snaps):
        t = ts.timestamp()
        while j < len(ticks) and ticks[j][0].timestamp() <= t:
            if ticks[j][2]:
                janela.append((ticks[j][0].timestamp(), ticks[j][2]))
            j += 1
        corte = t - 30
        while janela and janela[0][0] < corte:
            janela.pop(0)

        if pos is not None:
            av = (mid - pos["ent"]) * pos["dir"]
            if av >= alvo:
                pnls.append(alvo - est.CUSTO)
                pos = None
            elif av <= -stop:
                pnls.append(-stop - est.CUSTO)
                pos = None
            continue

        comp = sum(1 for _, l in janela if l > 0)
        vend = sum(1 for _, l in janela if l < 0)
        d, _ = est.decisao_entrada(mid, comp, vend, zonas_em(i), alvo, stop)
        if d:
            pos = {"ent": mid, "dir": d}

    n = len(pnls)
    tot = sum(pnls) if pnls else 0.0
    med = est.pct(pnls, 50) if pnls else None
    ac = sum(1 for x in pnls if x > 0)
    print(f"{label:26s} n={n:3d} total {tot:+8.1f} mediana "
          f"{'--' if med is None else f'{med:+6.1f}'} acerto {ac}/{n}")


def main(dia):
    snaps = A.carrega_mids(dia)
    ticks = A.carrega_ticks(dia)
    mids = [m for _, m in snaps]
    df = pd.DataFrame(snaps, columns=["t", "mid"])
    df["t"] = pd.to_datetime(df.t)

    print(f"=== {dia}: {len(snaps)} snaps, {len(ticks)} ticks ===")

    # Z1 — referencia: expansiva, recalculada a cada 60 s
    exp, prox = {}, df.t.iloc[0]
    for i in range(len(df)):
        t = df.t.iloc[i]
        if t < prox:
            continue
        prox = t + pd.Timedelta(seconds=60)
        if i >= 100:
            exp[i] = zonas_de_db(df.iloc[: i + 1])
    # para o indice i, a zona vigente e a ultima chave <= i
    chaves = sorted(exp)

    def zona_expansiva(i):
        k = max((c for c in chaves if c <= i), default=None)
        return exp[k] if k is not None else []

    est_dia = est.zonas_de(mids)
    est_curto = est.zonas_de(mids[-est.JAN_MEMORIA:])

    def zona_core_dia(i):
        return est_dia

    def zona_core_6000(i):
        ini = max(0, i + 1 - est.JAN_MEMORIA)
        return est.zonas_de(mids[ini: i + 1])

    # custo computacional de recalcular a cada passo: amostra
    import time
    t0 = time.perf_counter()
    for i in range(0, len(mids), max(1, len(mids) // 50)):
        zona_core_6000(i)
    ms = (time.perf_counter() - t0) / len(range(0, len(mids), max(1, len(mids) // 50))) * 1000
    print(f"(zonas_de sobre 6000 mids: {ms:.1f} ms por passo)\n")

    simula(snaps, ticks, zona_expansiva, "Z1 EXPANSIVA (referencia)")
    simula(snaps, ticks, zona_core_6000, "Z2 CORE 6000 (rolling)")
    simula(snaps, ticks, zona_core_dia, "Z3 CORE DIA (estatico)")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-11-16")
