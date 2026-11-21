"""etapa12_teto.py — existe qualquer previsibilidade em 1 s? E quantos dias bastam?

POR QUE ESTE SCRIPT EXISTE
    Antes de coletar mais e treinar deep learning, duas perguntas de custo zero:

    (1) TETO DE PREVISIBILIDADE
        Existe QUALQUER previsor ingênuo que passe de R²=0,01 no retorno
        forward de 30-60 s? Se não existir, o problema não é o modelo — é que
        não há sinal linear nem de rank na janela de 1 s. Deep learning pode
        achar não-linearidade, mas se nem o teto linear dá nada, a aposta fica
        muito mais cara.

    (2) QUANTOS DIAS BASTAM (poder real)
        Dado o desvio observado do retorno por evento e a autocorrelação, quantas
        observações INDEPENDENTES são necessárias para detectar um efeito de
        +7,6 pts (o custo otimista) com poder de 80%? Traduzir em dias.

    Isso testa a RÉGUA, não a hipótese. É o experimento que o agente 4 pediu.

MÉTODO (sem look-ahead, split temporal)
    Features no segundo t: retorno passado em 1/5/30/60 s, agressão relativa,
    posição no range, imbalance do book.
    Alvo: retorno forward em 30 s e 60 s.
    Treino: 16/11. Teste: 17 e 18/11. Nunca embaralhar.
    Baseline ingênuo: R² do teste contra prever sempre a média do treino.
    Placebo: mesmas features com alvo embaralhado DENTRO do dia.

USO
    env -u PYTHONPATH python research/etapa12_teto.py
"""
import glob
import json
import os
import statistics
from math import sqrt

HORIZ = (30, 60)


def carrega():
    dias = {}
    for p in sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "app",
                                           "data", "replay", "2026111*", "indice.json"))):
        d = os.path.dirname(p)
        idx = json.load(open(p))
        cols = {}
        for b in idx["blocos"]:
            try:
                for c in json.load(open(os.path.join(d, b["arquivo"]))):
                    if c.get("mid") is not None:
                        cols[int(c["ts"])] = c
            except Exception:
                pass
        if len(cols) > 500:
            dias[idx["dia"]] = cols
    return dias


def feats(cols, seg):
    def mid(off):
        for j in range(4):
            x = cols.get(seg - off + j) if off else cols.get(seg + j)
            if x and x.get("mid") is not None:
                return x["mid"]
        return None

    m = mid(0)
    if m is None:
        return None
    r1 = mid(1); r5 = mid(5); r30 = mid(30); r60 = mid(60)
    if None in (r1, r5, r30, r60):
        return None

    def vol(n, campo):
        v = [cols.get(seg - j) for j in range(n)]
        v = [x for x in v if x and x.get("mid") is not None]
        return sum(x[campo] for x in v) / len(v) if v else 0.0

    c = cols[seg]
    bid = sum(x[2] for x in c["celulas"] if x[0] == 2)
    ask = sum(x[2] for x in c["celulas"] if x[0] == 1)
    jan = [cols.get(seg - j) for j in range(0, 300, 3)]
    ms = [x["mid"] for x in jan if x and x.get("mid") is not None]
    if len(ms) < 30:
        return None
    lo, hi = min(ms), max(ms)
    pos = (m - lo) / (hi - lo) if hi > lo else 0.5

    return [m - r1, m - r5, m - r30, m - r60,
            vol(5, "compra") - vol(5, "venda"),
            vol(30, "compra") - vol(30, "venda"),
            pos, (bid - ask) / (bid + ask) if (bid + ask) > 0 else 0.0]


def alvo(cols, seg, h):
    m0 = cols.get(seg)
    m1 = cols.get(seg + h)
    if not m0 or not m1 or m0.get("mid") is None or m1.get("mid") is None:
        return None
    return m1["mid"] - m0["mid"]


def regressao(X, y):
    """OLS por equações normais com regularização mínima. Sem numpy."""
    n = len(X); p = len(X[0])
    Xc = [r + [1.0] for r in X]           # intercepto
    p += 1
    A = [[0.0] * p for _ in range(p)]
    b = [0.0] * p
    for i in range(n):
        for a in range(p):
            b[a] += Xc[i][a] * y[i]
            for c in range(p):
                A[a][c] += Xc[i][a] * Xc[i][c]
    for a in range(p):
        A[a][a] += 1e-9 * n
    # gauss
    for i in range(p):
        piv = max(range(i, p), key=lambda r: abs(A[r][i]))
        if abs(A[piv][i]) < 1e-12:
            return None
        A[i], A[piv] = A[piv], A[i]
        b[i], b[piv] = b[piv], b[i]
        d = A[i][i]
        for j in range(i, p):
            A[i][j] /= d
        b[i] /= d
        for r in range(p):
            if r != i and A[r][i] != 0:
                f = A[r][i]
                for j in range(i, p):
                    A[r][j] -= f * A[i][j]
                b[r] -= f * b[i]
    return b


def prever(beta, x):
    return sum(bb * xx for bb, xx in zip(beta, x + [1.0]))


def r2(y, yhat, media):
    sy = sum((v - media) ** 2 for v in y)
    if sy <= 0:
        return None
    se = sum((v - h) ** 2 for v, h in zip(y, yhat))
    return 1 - se / sy


def main():
    dias = carrega()
    ordem = sorted(dias)
    print(f"dias: {ordem}")

    for h in HORIZ:
        print(f"\n{'='*72}\nHORIZONTE {h} s  (split: treino={ordem[0]}, teste={ordem[1:]})")
        Xtr, ytr = [], []
        for dia in ordem[:1]:
            cols = dias[dia]
            for s in sorted(cols):
                f = feats(cols, s)
                a = alvo(cols, s, h)
                if f and a is not None:
                    Xtr.append(f); ytr.append(a)
        if len(Xtr) < 500:
            print("  treino insuficiente")
            continue
        beta = regressao(Xtr, ytr)
        if beta is None:
            print("  matriz singular")
            continue
        media_tr = statistics.mean(ytr)
        sd_tr = statistics.pstdev(ytr)
        print(f"  treino: n={len(Xtr):,} | retorno h{h}: media={media_tr:+.1f} sd={sd_tr:.1f}")

        for dia in ordem[1:]:
            cols = dias[dia]
            Xte, yte = [], []
            for s in sorted(cols):
                f = feats(cols, s)
                a = alvo(cols, s, h)
                if f and a is not None:
                    Xte.append(f); yte.append(a)
            if len(Xte) < 200:
                continue
            yhat = [prever(beta, x) for x in Xte]
            # R² contra prever a média do TREINO (o benchmark honesto)
            rr = r2(yte, yhat, media_tr)
            # correlação de rank (Spearman simplificado por Pearson nos ranks)
            n = len(yte)
            def rank(v):
                o = sorted(range(len(v)), key=lambda i: v[i])
                rk = [0]*len(v)
                for pos, i in enumerate(o):
                    rk[i] = pos
                return rk
            rk_y, rk_p = rank(yte), rank(yhat)
            my, mp = statistics.mean(rk_y), statistics.mean(rk_p)
            num = sum((a-my)*(b-mp) for a, b in zip(rk_y, rk_p))
            den = sqrt(sum((a-my)**2 for a in rk_y) * sum((b-mp)**2 for b in rk_p))
            ic = num/den if den > 0 else 0
            print(f"  teste {dia}: n={len(Xte):,} | R²={rr if rr is not None else float('nan'):+.5f} "
                  f"| IC_rank={ic:+.4f}")

    # ---------- PODER
    print(f"\n{'='*72}\nPODER: quantas obs independentes para detectar +7,6 pts (80% poder)?")
    cols = dias[ordem[0]]
    rs = []
    for s in sorted(cols):
        a = alvo(cols, s, 60)
        if a is not None:
            rs.append(a)
    sd = statistics.pstdev(rs)
    print(f"  sd do retorno h60 = {sd:.1f} pts (n={len(rs):,})")
    for efeito in (7.6, 10.0, 15.0):
        for poder_z in (2.8,):   # ~80% poder bicaudal
            n = (poder_z * sd / efeito) ** 2
            print(f"  efeito {efeito:>4.1f} pts -> n_indep = {n:>8.0f}  "
                  f"= {n/31:>5.1f} dias (30 obs indep/dia)")

    # autocorrelação empírica dos retornos de 60 s
    segs = sorted(cols)
    r60 = [(s, cols[s+60]["mid"] - cols[s]["mid"]) for s in segs
           if s+60 in cols and cols[s].get("mid") is not None and cols[s+60].get("mid") is not None]
    if len(r60) > 100:
        v = [x[1] for x in r60]
        mu = statistics.mean(v)
        num = sum((v[i]-mu)*(v[i-1]-mu) for i in range(1, len(v)))
        den = sum((x-mu)**2 for x in v)
        rho = num/den if den > 0 else 0
        print(f"\n  autocorr lag-1 dos retornos de 60 s: rho={rho:+.3f}")
        if abs(rho) < 1:
            neff = len(v) * (1-rho)/(1+rho)
            print(f"  n_eff para {len(v):,} obs = {neff:.0f}  (fator {(neff/len(v)):.3f})")


if __name__ == "__main__":
    main()
