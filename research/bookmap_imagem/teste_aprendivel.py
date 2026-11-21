"""TESTE DE APRENDIBILIDADE com rotulo-sintetico, ANTES de pedir anotacao humana.

Pergunta: dado um rotulo definido por FORMA 2D no patch tempo x preco, quanto
um classificador com o vocabulario atual (10 resumos escalares) perde frente
a um classificador que ve o patch como imagem? Se o gap for grande e o patch
aprender, entao ha' representacao: o que o humano ve e' geometrico.

ATENCAO ao modo de falha medido na primeira versao: normalizar cada coluna do
patch por quantil cria um rotulo que, por construcao, e' funcao da DISTRIBUICAO
marginal (anula a informacao de intensidade). AUC ~0.5 nas duas representacoes
nao significa "nao e' aprendivel" -- significa que o rotulo nao dependia da
imagem. Rotulos sinteticos so servem para CALIBRAR o protocolo; o que decide
e' o rotulo humano.

Uso: python teste_aprendivel.py [AAAAMMDD] [modo]
  modo=parede   : nivel distante do mid com volume absoluto alto sustentado
  modo=assimetria: lado com volume total 3x o outro por >= 30s
"""
import json
import sys
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
REPLAY = RAIZ / "app" / "data" / "replay"
JANELA = 60
STRIDE = 10
PASSO = 5.0        # 1 tick
MEIA_FAIXA = 150.0  # +-150 pts: cobre a profundidade util observada (24-51 niveis)
N_GRADE = int(2 * MEIA_FAIXA / PASSO) + 1


def carrega(dia):
    por_ts = {}
    for b in sorted((REPLAY / dia).glob("bloco_*.json")):
        for l in json.loads(b.read_text()):
            m = l.get("mid")
            if m is None or (isinstance(m, float) and m != m):
                continue
            por_ts[int(round(l["ts"]))] = l
    return [por_ts[k] for k in sorted(por_ts)]


def patch_precos(linhas, i, centro=None):
    """(JANELA, N) volume por preco ABSOLUTO no patch [i-JANELA+1, i]."""
    precos = sorted({pr for t in linhas[i - JANELA + 1:i + 1] for _, pr, _ in t["celulas"]})
    idx = {pr: k for k, pr in enumerate(precos)}
    M = np.zeros((JANELA, len(precos)))
    for j, t in enumerate(range(i - JANELA + 1, i + 1)):
        for lado, pr, v in linhas[t]["celulas"]:
            M[j, idx[pr]] += v * (1 if lado == 1 else -1)
    return M, np.array(precos)


def perfil_relativo(M, precos, mid, n=N_GRADE):
    """Reamostra o perfil medio para grade relativa ao mid (mesmo shape p/ todos).
    carga na grade = volume liquido * (preco - mid) / PASSO  -> preserva o lado."""
    perfil = M.sum(0)  # volume liquido por preco no patch
    grade = mid + (np.arange(n) - n // 2) * PASSO
    if len(precos) < 2:
        return np.zeros(n)
    return np.interp(grade, precos, perfil, left=0.0, right=0.0)


def features_fixas(M, precos):
    """10 resumos escalares: o vocabulario atual. Nada de topologia."""
    l = M.sum(1)
    v = np.abs(M).sum(1)
    bid, ask = np.clip(M, 0, None), np.clip(-M, 0, None)
    return np.array([
        l.mean(), l.std(), l[-1], l[-20:].mean(), l[:20].mean(),
        v.mean(), v.std() / (v.mean() + 1e-9),
        bid.sum(), ask.sum(),
        np.polyfit(np.arange(JANELA), l, 1)[0],
    ])


def rotulo(M, precos, modo, mid):
    if modo == "parede":
        # nivel distante >= 20 pts do mid, com volume >= 400 contratos em >= 30s
        dist = np.abs(precos - mid) >= 20
        persist = ((np.abs(M) >= 400).sum(0) * (dist)) >= 30
        return float(persist.any())
    if modo == "assimetria":
        # um lado com >=1,8x o outro em >=20s do patch, e desequilibrio assinado
        bid, ask = np.clip(M, 0, None).sum(1), np.clip(-M, 0, None).sum(1)
        razao = np.maximum(bid, ask) / (np.minimum(bid, ask) + 1e-9)
        return float((razao >= 1.8).sum() >= 20)
    if modo == "duplo_pico":
        # FORMA pura: o perfil medio de volume tem 2 modas separadas >= 30 pts,
        # cada uma >= 60% da moda global. Isso e' 2D por definicao: nenhum
        # escalar de saida (min/max/media/assimetria) distingue 1 pico de 2.
        perfil = np.abs(M).sum(0)
        if len(perfil) < 5 or perfil.max() <= 0:
            return 0.0
        k = 3
        sm = np.convolve(perfil, np.ones(k) / k, mode="same")
        pr = precos[np.r_[False, (sm[1:-1] > sm[:-2]) & (sm[1:-1] >= sm[2:]), False]]
        h = sm.max()
        if len(pr) < 2:
            return 0.0
        for a in range(len(pr)):
            for b in range(a + 1, len(pr)):
                if pr[b] - pr[a] >= 30:
                    ha = sm[precos == pr[a]].max()
                    hb = sm[precos == pr[b]].max()
                    if ha >= 0.6 * h and hb >= 0.6 * h:
                        return 1.0
        return 0.0
    raise SystemExit(f"modo desconhecido: {modo}")


def main():
    dia = sys.argv[1] if len(sys.argv) > 1 else "20261118"
    modo = sys.argv[2] if len(sys.argv) > 2 else "parede"
    linhas = carrega(dia)
    T = len(linhas)
    Xi, Xf, y = [], [], []
    for i in range(JANELA, T - JANELA, STRIDE):
        M, pr = patch_precos(linhas, i)
        Xi.append(perfil_relativo(M, pr, linhas[i]["mid"]))
        Xf.append(features_fixas(M, pr))
        y.append(rotulo(M, pr, modo, linhas[i]["mid"]))
    Xi, Xf, y = np.array(Xi), np.array(Xf), np.array(y)
    print(f"dia={dia} modo={modo} patches={len(y)} positivos={int(y.sum())} ({y.mean()*100:.1f}%)")
    if y.sum() < 10 or (len(y) - y.sum()) < 10:
        print("  desbalanceado demais -- ajustar limiar do rotulo")
        return
    blocos = np.array_split(np.arange(len(y)), 5)
    for nome, X in [("features fixas (10)", Xf), ("imagem perfil (1 x N preco)", Xi)]:
        aucs = []
        for b in blocos:
            tr = np.setdiff1d(np.arange(len(y)), b)
            a = _auc_cv(X[tr], y[tr], X[b], y[b])
            if a is not None:
                aucs.append(a)
        print(f"  {nome}: AUC media 5 folds contiguos = {np.mean(aucs):.3f} "
              f"(min {np.min(aucs):.2f}, max {np.max(aucs):.2f})")


def _auc_cv(Xtr, ytr, Xte, yte):
    if ytr.sum() < 5 or ytr.sum() > len(ytr) - 5 or len(np.unique(yte)) < 2:
        return None
    mu, sd = Xtr.mean(0), Xtr.std(0) + 1e-9
    Z = (Xtr - mu) / sd
    Zt = (Xte - mu) / sd
    w, b = np.zeros(Z.shape[1]), 0.0
    for _ in range(25):
        p = 1 / (1 + np.exp(-np.clip(Z @ w + b, -30, 30)))
        g = np.append(Z.T @ (p - ytr) + 0.1 * w, np.sum(p - ytr))
        A = np.zeros((len(w) + 1, len(w) + 1))
        A[:len(w), :len(w)] = (Z * (p * (1 - p))[:, None]).T @ Z + 0.1 * np.eye(len(w))
        A[:len(w), len(w)] = A[len(w), :len(w)] = (p * (1 - p)) @ Z
        A[len(w), len(w)] = (p * (1 - p)).sum()
        try:
            d = np.linalg.solve(A, g)
        except np.linalg.LinAlgError:
            return None
        w, b = w - d[:len(w)], b - d[len(w)]
    return _auc(Zt @ w + b, yte)


def _auc(s, y):
    pos, neg = s[y == 1], s[y == 0]
    if not len(pos) or not len(neg):
        return None
    return float((pos[:, None] > neg[None, :]).mean())


if __name__ == "__main__":
    main()
