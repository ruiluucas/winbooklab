"""Quanto de dado um rotulo HUMANO rende? Mede a densidade de eventos raros.

O problema medido antes: o vocabulario de features fixas casa ~5 segundos por
dia (pedido eram 200 vizinhos por caso). Isso NAO prova que o padrao e' raro;
prova que o ESPACO DE COMPARACAO e' grosseiro. Abaixo, a mesma conta com um
descritor de FORMA de 4 numeros (persistencia e geometria), para ver quantos
segundos do dia satisfazem cada criterio.

Uso: python densidade_eventos.py [AAAAMMDD]
"""
import json
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
REPLAY = RAIZ / "app" / "data" / "replay"


def carrega(dia):
    por_ts = {}
    for b in sorted((REPLAY / dia).glob("bloco_*.json")):
        for l in json.loads(b.read_text()):
            m = l.get("mid")
            if m is None or (isinstance(m, float) and m != m):
                continue
            por_ts[int(round(l["ts"]))] = l
    return [por_ts[k] for k in sorted(por_ts)]


def main():
    dia = sys.argv[1] if len(sys.argv) > 1 else "20261118"
    linhas = carrega(dia)
    T = len(linhas)
    mid = np.array([l["mid"] for l in linhas])
    # serie por segundo: volume total por lado e por preco (grade relativa ao mid)
    n = 41  # +-100 pts em passo 5
    grade = lambda m: m + (np.arange(n) - n // 2) * 5.0
    V = np.zeros((T, n))
    for i, l in enumerate(linhas):
        for lado, pr, v in l["celulas"]:
            k = int(round((pr - mid[i]) / 5.0)) + n // 2
            if 0 <= k < n:
                V[i, k] += v
    # 1) persistencia de bloco: nivel (relativo) acima de 3x a mediana do dia
    med = np.median(V, axis=0) + 1e-9
    alt = (V >= 3 * med)
    # rolamento de 20s da mesma coluna relativa
    cum = np.cumsum(alt, axis=0)
    jan = cum.copy()
    jan[20:] = cum[20:] - cum[:-20]
    persist = jan >= 15
    frac = persist.mean(0)
    print(f"dia={dia} T={T}s  niveis relativos={n} (+-100 pts)")
    print("  fracao do tempo com bloco persistente >=15/20s, por nivel (coluna):")
    print("  " + " ".join(f"{f*100:.0f}" for f in (frac * 100).round().astype(int)))
    print(f"  segundos do dia com ALGUM bloco persistente: "
          f"{int((persist.any(1)).sum())} ({persist.any(1).mean()*100:.1f}%)")

    # 2) quantos 'eventos independentes' (transicoes 0->1 do criterio anterior)
    s = persist.any(1).astype(int)
    n_ev = int((np.diff(np.r_[0, s]) == 1).sum())
    print(f"  episodios independentes (transicoes 0->1): {n_ev} em {T/3600:.1f}h "
          f"-> {n_ev/(T/3600):.1f}/h")

    # 3) quantos desses episodios sao 'marcantes' (fluxo >= 2x mediana do dia)
    fluxo = np.abs(np.diff(V.sum(1)))
    lim = np.quantile(fluxo, 0.90)
    marca = fluxo >= lim
    print(f"  segundos com fluxo >= p90 do dia: {int(marca.sum())} "
          f"({marca.mean()*100:.1f}%)")

    # 4) quanto o mid anda em 60s e quantos 'toques de topo' o humano veria
    # topo local: mid em quantil >=0.95 do range dos ultimos 120s
    r = np.zeros(T)
    for i in range(120, T):
        w = mid[i - 120:i]
        r[i] = (mid[i] - w.min()) / (w.max() - w.min() + 1e-9)
    topo = r >= 0.90
    print(f"  segundos 'no topo' (pos >=90% do range 120s): {int(topo.sum())} "
          f"({topo.mean()*100:.1f}%)")
    s2 = topo.astype(int)
    print(f"  episodios de topo: {int((np.diff(np.r_[0, s2]) == 1).sum())}")


if __name__ == "__main__":
    main()
