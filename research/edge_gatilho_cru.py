"""O gatilho cru tem edge? (09/12/2026)

A PERGUNTA QUE DECIDE TUDO

    A ablação mostrou: gatilho de agressão de 30 s sem filtro nenhum dá
    +0,36/op em 08/12 (n=228) sobre custo de 5,06. As três camadas pioram.

    +0,36/op é indistinguível de zero? Ou é edge pequeno e real?

    Este script responde com três números que a média sozinha não dá:

        1  erro-padrão e t de Student — a média é significativa?
        2  bootstrap de blocos — as observações adjacentes são correlacionadas?
        3  controle aleatório NA MESMA GEOMETRIA — o gatilho bate o acaso?

POR QUE BOOTSTRAP DE BLOCOS E NÃO O t INGÊNUO

    Com 1 posição por vez, trades consecutivos compartilham o mesmo regime
    de mercado (uma tendência de 20 min contém 5+ trades). O t de Student
    supõe independência e por isso SUBESTIMA o erro-padrão grosseiramente —
    é a forma mais comum de inflar a significância de uma estratégia.

    Bootstrap de blocos preserva a dependência local: reamostra SEGMENTOS
    contíguos em vez de trades soltos. Se os dois concordarem, a leitura é
    robusta; se divergirem, o t ingênuo mentiu.

O QUE NÃO É TESTADO

    Não testa o dia 09/12 (coleta ainda rodando). Um dia não decide — mas um
    dia incerto JÁ basta para não avançar.
"""
from __future__ import annotations

import os
import random
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import ablacao_fluxo_vp as A  # noqa: E402
import fluxo_vp as F  # noqa: E402
import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

CUSTO = float(CUSTO_SEM_SPREAD)
SEMENTE = 20261209


def bootstrap_blocos(br: list[float], n_blocos: int = 2000,
                     tam: int = 10) -> tuple[float, float]:
    """Intervalo de confiança 95% por bootstrap de BLOCOS contíguos.

    Blocos de tamanho `tam` -> preserva a correlação entre trades vizinhos.
    `tam=10` é ~meia hora de operação com cooldown de 180 s.
    """
    rng = random.Random(SEMENTE)
    n = len(br)
    medias = []
    for _ in range(n_blocos):
        amostra = []
        while len(amostra) < n:
            ini = rng.randrange(0, max(1, n - tam + 1))
            amostra.extend(br[ini:ini + tam])
        amostra = amostra[:n]
        medias.append(statistics.fmean(amostra) - CUSTO)
    medias.sort()
    lo = medias[int(0.025 * len(medias))]
    hi = medias[int(0.975 * len(medias))]
    return lo, hi


def controle_aleatorio(s, n_trades: int, alvo: float, stop: float,
                       horizonte: int, n_rep: int = 300) -> list[float]:
    """Mesma geometria, entradas aleatórias, mesma regra de 1 posição.

    Devolve a distribuição das médias líquidas por repetição. Isso é o que o
    gatilho tem de bater: se a média real cai dentro dessa distribuição,
    o gatilho não carrega informação.
    """
    rng = random.Random(SEMENTE + 1)
    idx = list(range(6, len(s) - 2))
    medias = []
    for _ in range(n_rep):
        escolhas = sorted(rng.sample(idx, min(n_trades, len(idx))))
        br = []
        ocupado = None
        for i in escolhas:
            if ocupado is not None and i <= ocupado:
                continue
            d = rng.choice((1, -1))
            r, i_sai = F.executa(s, i, d, alvo, stop, horizonte)
            br.append(r["bruto"])
            ocupado = i_sai
        if br:
            medias.append(statistics.fmean(br) - CUSTO)
    return medias


def principal() -> int:
    cur = M.conecta().cursor()
    dia = "2026-12-08"
    print(f"carregando {dia}…", flush=True)
    ticks = M.carrega_ticks(cur, dia)
    s = M.monta_sensores(ticks, M.pivot_book(M.carrega_book(cur, dia)))
    poc_t, vah_t, val_t = M.estruturas_progressivas(ticks)
    ts_t = pd.DatetimeIndex(ticks["ts"])
    pos = np.clip(ts_t.searchsorted(pd.DatetimeIndex(s.index),
                                    side="right") - 1, 0, len(ticks) - 1)
    poc, vah, val = poc_t.to_numpy()[pos], vah_t.to_numpy()[pos], val_t.to_numpy()[pos]

    # gatilho cru: nenhuma camada
    pars = F.ParametrosFluxo(usar_camada1=False, usar_camada2=False,
                             usar_camada3=False)
    tr = A.roda_um(s, poc, vah, val, 168_100.0, pars)
    br = [t["bruto"] for t in tr]
    liq = [x - CUSTO for x in br]
    n = len(liq)
    med = statistics.fmean(liq)
    sd = statistics.stdev(liq)

    print()
    print("=" * 72)
    print(f"GATILHO CRU — {dia}   n={n}")
    print("=" * 72)
    print(f"  bruto/op    : {statistics.fmean(br):+7.2f}")
    print(f"  líquido/op  : {med:+7.2f}")
    print(f"  desvio      : {sd:7.2f}")
    print(f"  acerto      : {100 * sum(1 for x in liq if x > 0) / n:5.1f}%")

    # 1) t de Student ingênuo (supõe independência — otimista)
    ep = sd / (n ** 0.5)
    print(f"\n  ERRO-PADRÃO INGÊNUO: {ep:.2f}   t = {med / ep:+.2f}")
    print("  (supõe trades independentes — provavelmente otimista)")

    # 2) bootstrap de blocos
    lo, hi = bootstrap_blocos(br)
    print(f"\n  BOOTSTRAP DE BLOCOS (tam=10): IC95 = [{lo:+.2f}, {hi:+.2f}]")
    if lo > 0:
        print("  -> positivo mesmo com correlação: há indício de edge")
    elif hi < 0:
        print("  -> negativo mesmo com correlação: perde")
    else:
        print("  -> cruza zero: a média NÃO é distinguível de zero")

    # 3) controle aleatório na mesma geometria
    print("\n  controle aleatório (mesma geometria, 300 repetições)…", flush=True)
    ctrl = controle_aleatorio(s, n, pars.alvo_pts, pars.stop_pts,
                              pars.horizonte_s)
    ctrl.sort()
    p5, p50, p95 = (ctrl[int(0.05 * len(ctrl))], ctrl[int(0.5 * len(ctrl))],
                    ctrl[int(0.95 * len(ctrl))])
    dentro = sum(1 for c in ctrl if c <= med) / len(ctrl)
    print(f"    média aleatória: p5 {p5:+.2f}  p50 {p50:+.2f}  p95 {p95:+.2f}")
    print(f"    o gatilho ({med:+.2f}) está no percentil {100 * dentro:.0f}")
    print("    -> acima de ~95 para ser distinguível do acaso")

    print()
    print("=" * 72)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
