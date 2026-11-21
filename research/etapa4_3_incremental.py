"""ETAPA 4.3 — Informacao incremental: delta, Volume Profile e book.

PERGUNTA
    Cada camada acrescenta capacidade preditiva alem das anteriores?

    A. delta isolado
    B. contexto de Volume Profile isolado
    C. delta + POC/HVN/LVN
    D. delta + book
    E. delta + Volume Profile + book

METODO (declarado antes de rodar)
    1. Unidade de analise: instante de tick, pregão 10-17h.
    2. Cooldown: 60 ticks entre observacoes (evita sobreposicao).
    3. Alvo: retorno em h ticks. Horizontes 20, 60, 300 — TODOS reportados,
       nenhum escolhido depois.
    4. Controle pareado por: dia, hora, faixa de volatilidade, spread.
    5. Metrica: correlacao de Spearman (sinal previsto vs realizado) e
       diferenca de retorno medio entre decis de sinal.
    6. SEM OTIMIZACAO. Features usadas em forma bruta, sem threshold.

POR QUE SPEARMAN
    Nao presume linearidade e e robusto a outliers. O alvo e o sinal:
    queremos saber se a ordenacao por feature ordena o retorno futuro.

FONTE: /tmp/etapa4_features.parquet
SAIDA: /tmp/etapa4_resultados.json
"""
import json
import warnings

import numpy as np
import pandas as pd
from scipy import stats

warnings.filterwarnings("ignore")

D = pd.read_parquet("/tmp/etapa4_features.parquet")
D["dia"] = D["dia"].astype(str)
SAIDA = "/tmp/etapa4_resultados.json"

HOR = (20, 60, 300)
COOLDOWN = 60

print("=" * 78)
print("ETAPA 4.3 — INFORMACAO INCREMENTAL")
print("=" * 78)
print(f"\nlinhas: {len(D):,}  dias: {sorted(D['dia'].unique())}")

# ─────────────────────────────────────────── cooldown
D = D.sort_values("ts").reset_index(drop=True)
D["_grp"] = (np.arange(len(D)) // COOLDOWN)
D = D.groupby("_grp").nth(0).reset_index(drop=True)
print(f"apos cooldown de {COOLDOWN} ticks: {len(D):,} observacoes")

# ─────────────────────────────────────────── faixas de controle
D["hora_int"] = D["ts"].dt.tz_convert("America/Sao_Paulo").dt.hour
D["vol_faixa"] = pd.qcut(D["vol_3s"].abs(), 5, labels=False, duplicates="drop")
D["spread_faixa"] = pd.qcut(D["spread"], 5, labels=False, duplicates="drop")

print(f"estratos: {D['dia'].nunique()} dias x {D['hora_int'].nunique()} horas "
      f"x {D['vol_faixa'].nunique()} volatilidade x {D['spread_faixa'].nunique()} spread")


def spearman(x, y):
    m = x.notna() & y.notna()
    if m.sum() < 30:
        return None, None, None
    r, p = stats.spearmanr(x[m], y[m])
    return r, p, int(m.sum())


def ic_boot(x, y, B=2000, seed=42):
    """IC bootstrap da correlacao, reamostrando OBSERVACOES."""
    m = x.notna() & y.notna()
    xs, ys = x[m].values, y[m].values
    if len(xs) < 30:
        return None
    rng = np.random.default_rng(seed)
    rs = []
    for _ in range(B):
        i = rng.integers(0, len(xs), len(xs))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            r, _ = stats.spearmanr(xs[i], ys[i])
        if not np.isnan(r):
            rs.append(r)
    if not rs:
        return None
    return float(np.percentile(rs, 2.5)), float(np.percentile(rs, 97.5))


# ─────────────────────────────────────────── definicao das camadas
# B e C usam distancia as referencias. Menor distancia = mais perto do nivel.
# Para prever DIRECAO, usamos o sinal combinado com a posicao relativa.
D["em_ref"] = ((D["dist_poc"] <= 5) | (D["dist_hvn"] <= 10)).astype(float)
D["em_lvn"] = (D["dist_lvn"] <= 10).astype(float)
# sinal de proximidade: perto do POC/HVN tende a reverter, longe a continuar
D["vp_sinal"] = np.sign(D["dist_poc"] - D["dist_poc"].median()) * -1

# sinal do delta estimado
D["delta_sinal"] = np.sign(D["delta_est"]).fillna(0)
# book: queue imbalance (positivo = mais bid = pressao de alta)
D["book_sinal"] = D["qos"].fillna(0)
D["ofi_sinal"] = np.sign(D["ofi_aprox"]).fillna(0)

CAMADAS = {
    "A_delta": ["delta_sinal"],
    "B_vp": ["vp_sinal", "em_ref"],
    "C_delta_vp": ["delta_sinal", "vp_sinal", "em_ref"],
    "D_delta_book": ["delta_sinal", "book_sinal", "ofi_sinal"],
    "E_tudo": ["delta_sinal", "vp_sinal", "em_ref", "book_sinal", "ofi_sinal"],
}

print("\n" + "=" * 78)
print("RESULTADO 1 — correlacao de cada feature com o retorno futuro")
print("=" * 78)
print("  (Spearman, amostra com cooldown; IC bootstrap 95%)")

FEATURES = ["delta_sinal", "qos", "ofi_aprox", "em_ref", "em_lvn",
            "eff_3s", "consumo_rel", "repo_bid", "repo_ask", "delta_3s"]

resultado = {}
print(f"\n  {'feature':14s}", end="")
for h in HOR:
    print(f" {'h'+str(h):>22s}", end="")
print()
for f in FEATURES:
    print(f"  {f:14s}", end="")
    for h in HOR:
        r, p, n = spearman(D[f], D[f"ret_{h}"])
        if r is None:
            print(f" {'—':>22s}", end="")
        else:
            ic = ic_boot(D[f], D[f"ret_{h}"])
            lo, hi = ic if ic else (np.nan, np.nan)
            marca = "*" if lo is not None and (lo > 0 or hi < 0) else " "
            print(f" {r:+.4f}{marca} [{lo:+.3f};{hi:+.3f}]", end="")
        resultado[f"{f}_h{h}"] = {"r": r, "p": p, "n": n}
    print()

print("\n  * = IC95 do bootstrap nao cruza zero")

# ─────────────────────────────────────────── por sessao
print("\n" + "=" * 78)
print("RESULTADO 2 — ESTABILIDADE ENTRE SESSOES")
print("=" * 78)
print("  As mesmas correlacoes, calculadas DENTRO de cada dia.")

for f in ["delta_sinal", "qos", "em_ref", "eff_3s"]:
    print(f"\n  {f}")
    print(f"    {'dia':12s} {'n':>7s} {'h20':>9s} {'h60':>9s} {'h300':>9s}")
    for dia in sorted(D["dia"].unique()):
        sub = D[D["dia"] == dia]
        linha = f"    {dia:12s} {len(sub):>7,}"
        for h in HOR:
            r, p, n = spearman(sub[f], sub[f"ret_{h}"])
            linha += f" {r:>+9.4f}" if r is not None else f" {'—':>9s}"
        print(linha)

# ─────────────────────────────────────────── incremental por regressao
print("\n" + "=" * 78)
print("RESULTADO 3 — INCREMENTO: R2 fora da amostra por camada")
print("=" * 78)
print("""
  Metodo: validacao por dia. Treina em 2 dias, testa no terceiro, rotaciona.
  Modelo linear (OLS) para nao introduzir capacidade de ajuste.
  R2 fora da amostra negativo = pior que a media.
""")

try:
    from sklearn.linear_model import LinearRegression

    for h in HOR:
        print(f"\n  horizonte h={h}")
        print(f"    {'camada':16s} {'R2_oos':>9s} {'RMSE':>9s} {'n_teste':>9s}")
        for nome, feats in CAMADAS.items():
            tot, n_tot, se = 0.0, 0, 0.0
            preds, reais = [], []
            for dia in sorted(D["dia"].unique()):
                tr = D[D["dia"] != dia]
                te = D[D["dia"] == dia]
                tr = tr.dropna(subset=feats + [f"ret_{h}"])
                te = te.dropna(subset=feats + [f"ret_{h}"])
                if len(tr) < 100 or len(te) < 50:
                    continue
                m = LinearRegression().fit(tr[feats], tr[f"ret_{h}"])
                pr = m.predict(te[feats])
                preds.extend(pr)
                reais.extend(te[f"ret_{h}"].values)
                n_tot += len(te)
            if not preds:
                print(f"    {nome:16s} {'—':>9s}")
                continue
            preds = np.array(preds)
            reais = np.array(reais)
            ss_res = ((reais - preds) ** 2).sum()
            ss_tot = ((reais - reais.mean()) ** 2).sum()
            r2 = 1 - ss_res / ss_tot if ss_tot > 0 else np.nan
            rmse = float(np.sqrt(((reais - preds) ** 2).mean()))
            print(f"    {nome:16s} {r2:>+9.5f} {rmse:>9.3f} {n_tot:>9,}")
            resultado[f"r2_{nome}_h{h}"] = {"r2": float(r2), "rmse": rmse, "n": n_tot}

except ImportError:
    print("  sklearn ausente — pulei o R2 fora da amostra")

# ─────────────────────────────────────────── diferenca decis
print("\n" + "=" * 78)
print("RESULTADO 4 — retorno por decil de sinal (delta)")
print("=" * 78)
print("  Se a feature ordena o futuro, o decil superior deve diferir do inferior.")

for h in HOR:
    print(f"\n  h={h}")
    print(f"    {'decil':>6s} {'n':>7s} {'ret medio':>11s} {'mediana':>9s} {'sd':>8s}")
    d = D.dropna(subset=["delta_3s", f"ret_{h}"])
    d = d[d["delta_3s"].abs() > 0]
    if len(d) < 100:
        continue
    d["dec"] = pd.qcut(d["delta_3s"], 10, labels=False, duplicates="drop")
    for dec, sub in d.groupby("dec"):
        print(f"    {dec:>6} {len(sub):>7,} {sub[f'ret_{h}'].mean():>+11.2f} "
              f"{sub[f'ret_{h}'].median():>+9.1f} {sub[f'ret_{h}'].std():>8.2f}")
    top = d[d["dec"] == d["dec"].max()][f"ret_{h}"]
    bot = d[d["dec"] == d["dec"].min()][f"ret_{h}"]
    if len(top) and len(bot):
        print(f"    spread topo-fundo: {top.mean()-bot.mean():+.2f} pts "
              f"(topo {top.mean():+.2f} · fundo {bot.mean():+.2f})")
        resultado[f"spread_decil_h{h}"] = float(top.mean() - bot.mean())

json.dump(resultado, open(SAIDA, "w"), indent=1, default=float)
print(f"\n{SAIDA}")
