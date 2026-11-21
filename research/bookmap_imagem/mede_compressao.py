"""Quanto do que o humano VE se perde ao comprimir o bookmap em 1 numero por segundo?

Roda sobre o replay ja exportado (app/data/replay/<dia>/bloco_*.json), que tem
332 colunas de preco x N segundos por bloco, com volume por nivel e lado.

Imprime tres medidas:
  A) redundancia: quantos segundos do dia caem no mesmo bin de um descritor
     escalar tipico (OBI dos 5 niveis quentes). Se 90% dos segundos tem
     'vizinho', o casamento de vizinhos de qualquer detector por feature fixa
     vai devolver milhares de falsos positivos.
  B) informacao de forma: quanto da variancia de um resumo rico (perfil de
     volume dos 10 niveis ao redor do mid) NAO e explicada por mid e pelo
     passado do resumo. Esse residuo e o que a imagem carrega alem do preco.
  C) custo do nivel 1: correlacao entre 'fluxo visto no nivel 1' e 'fluxo em
     toda a profundidade'. Se for baixa, olhar so o topo do book perde quase
     tudo que o humano ve como bloco colorido.

Uso: python mede_compressao.py [AAAAMMDD]
"""
import json
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
REPLAY = RAIZ / "app" / "data" / "replay"


def carrega(dia):
    linhas = []
    for b in sorted((REPLAY / dia).glob("bloco_*.json")):
        linhas.extend(json.loads(b.read_text()))
    # segundos unicos, ordenados; descarta NaN no mid
    por_ts = {}
    for l in linhas:
        m = l.get("mid")
        if m is None or (isinstance(m, float) and m != m):
            continue
        por_ts[int(round(l["ts"]))] = l
    return [por_ts[k] for k in sorted(por_ts)]


def monta(linhas, n_niveis=5):
    """mid (T,), bid/ask (T, K niveis mais proximos), precos relativos."""
    T = len(linhas)
    mid = np.array([l["mid"] for l in linhas], dtype=float)
    B = np.zeros((T, n_niveis))
    A = np.zeros((T, n_niveis))
    for i, l in enumerate(linhas):
        bids = sorted([(pr, v) for n, pr, v in l["celulas"] if n == 1], key=lambda x: -x[0])
        asks = sorted([(pr, v) for n, pr, v in l["celulas"] if n == 2], key=lambda x: x[0])
        for k in range(min(n_niveis, len(bids))):
            B[i, k] = bids[k][1]
        for k in range(min(n_niveis, len(asks))):
            A[i, k] = asks[k][1]
    return mid, B, A


def binom(v, nbin=10):
    bordas = np.quantile(v, np.linspace(0, 1, nbin + 1)[1:-1])
    return np.digitize(v, bordas)


def main():
    dia = sys.argv[1] if len(sys.argv) > 1 else "20261118"
    linhas = carrega(dia)
    mid, B, A = monta(linhas)
    T = len(mid)
    print(f"dia={dia}  segundos={T}  mid min/max={mid.min():.0f}/{mid.max():.0f}")

    # ---- A) redundancia de descritores escalares
    soma_b, soma_a = B.sum(1), A.sum(1)
    obi = (soma_b - soma_a) / (soma_b + soma_a + 1e-9)
    vel = np.zeros(T)
    vel[60:] = mid[60:] - mid[:-60]
    for nome, v in [("OBI5", obi), ("vel60", vel)]:
        idx = binom(v)
        cont = np.bincount(idx, minlength=10) if idx.max() < 10 else np.bincount(idx)
        cont = sorted(cont.tolist(), reverse=True)
        print(f"  [{nome}] segundos por bin: max={cont[0]} mediana={int(np.median(cont))} "
              f"bins com >=200 vizinhos: {sum(1 for c in cont if c >= 200)}/{len(cont)}")
    # par (OBI, vel) -> combinacao
    pares = {}
    for a, b in zip(binom(obi), binom(vel)):
        pares[(a, b)] = pares.get((a, b), 0) + 1
    cont = sorted(pares.values(), reverse=True)
    print(f"  [OBI+vel 10x10] celulas ocupadas={len(cont)}/100 max={cont[0]} "
          f"celulas com >=200: {sum(1 for c in cont if c >= 200)}")

    # ---- B) informacao de forma (imagem x escalar)
    # resumo rico = perfil de volume dos 5 niveis de cada lado (10 numeros)
    X = np.hstack([B, A])
    Xn = (X - X.mean(0)) / (X.std(0) + 1e-9)
    midn = (mid - mid.mean()) / (mid.std() + 1e-9)
    # base = mid, mid^2, derivada; residuo de X nao explicado pelo preco
    base = np.column_stack([np.ones(T), midn, midn ** 2, np.gradient(midn)])
    resid = Xn - base @ np.linalg.lstsq(base, Xn, rcond=None)[0]
    var_total = Xn.var()
    var_no_preco = Xn.var() - resid.var()
    print(f"  [perfil 10 niveis] variancia explicada pelo preco: "
          f"{var_no_preco / var_total:.2f}; residuo (so visivel na imagem): {resid.var() / var_total:.2f}")

    # ---- C) nivel 1 x profundidade
    r = np.corrcoef(B[:, 0] + A[:, 0], soma_b + soma_a)[0, 1]
    print(f"  [nivel 1 vs profundidade total] corr volume = {r:.2f}")
    # fluxo: mudanca do volume acumulado por lado
    db, da = np.diff(soma_b), np.diff(soma_a)
    db1, da1 = np.diff(B[:, 0]), np.diff(A[:, 0])
    print(f"  [delta nivel1 vs delta total] corr bid={np.corrcoef(db1, db)[0,1]:.2f} "
          f"ask={np.corrcoef(da1, da)[0,1]:.2f}")

    # ---- D) quanto o humano aponta (topo + fluxo) tem sinal liquido? sanity
    fwd60 = np.full(T - 1, np.nan)
    fwd60[:-59] = mid[60:] - mid[:-60]
    agressao = (np.clip(db, 0, None) - np.clip(-da, 0, None))
    ok = ~np.isnan(fwd60)
    print(f"  [corr fluxo_delta_5niveis vs retorno 60s] = "
          f"{np.corrcoef(agressao[ok], fwd60[ok])[0,1]:+.3f}")

    # ---- E) quantos segundos 'extremos' existem de verdade no dia?
    # o humano aponta uns 6-10 casos por dia; a feature fixa marca 8 e acha ~5
    # segundos parecidos. Quantos segundos do dia estao acima de 3 desvios do
    # proprio contexto? Se for <30, o problema e' de ROTULO, nao de feature.
    z = np.abs(resid[:, 0])  # assimetria do nivel 1
    lim = np.quantile(z, 0.999)
    print(f"  [segundos atipicos >= p99.9 em assimetria] = {int((z >= lim).sum())}")


if __name__ == "__main__":
    main()
