#!/usr/bin/env python3
"""experimento_ml_microestrutura.py — 3 abordagens sobre o bloco limpo de 23/11.

ISOLADO DE PROPÓSITO
    Não importa `winbookcore` e não toca em `core/`. O motor de produção está
    congelado; se este experimento precisar de um indicador diferente, ele
    recalcula aqui. `test_referencia_a9.py` não é afetado por nada disto.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \
        research/experimento_ml_microestrutura.py

    O `env -u PYTHONPATH` é obrigatório: o shell tem um PYTHONPATH global que
    injeta um numpy incompatível neste venv.

O QUE ELE TESTA
    1. Barras de informação (volume/tick) vs. relógio fixo — qual tem retorno
       mais próximo de ruído branco (autocorrelação baixa, normalidade alta).
    2. Features de microestrutura + Triple Barrier labeling com split temporal
       purgado (70/30) e embargo.
    3. Dois modelos leves auditáveis: L1 logístico e LightGBM raso.

POR QUE O SPLIT É TEMPORAL E NÃO ALEATÓRIO
    Baralhar as barras vaza o futuro para o treino: a barra t+1 é quase igual
    à t, e o modelo aprende a prever o passado. Aqui treino é o começo do dia,
    teste é o fim, com embargo entre os dois.
"""
from __future__ import annotations

import os
import sys
import warnings

import numpy as np
import pandas as pd
import psycopg  # psycopg3 (02/12/2026), era psycopg2

warnings.filterwarnings("ignore")

DSN = os.getenv("WBL_RESEARCH_DSN") or \
    "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"
SIMB = "WINZ26"
DIA = "2026-11-23"
H_INI, H_FIM = "11:00", "15:00"

TICK = 5                       # 1 tick do WIN
CUSTO_ROUND_TRIP = 7.5         # pts (spread 5 + corretagem 2,5)

# Triple Barrier
TB_ALVO = 30.0
TB_STOP = -20.0
TB_HORIZONTE_S = 60

# Split
TREINO_FRAC = 0.70
EMBARGO_S = 300                # 5 min entre fim do treino e início do teste


# ═══════════════════════════════════════════════════════════ conexão
def conecta():
    return psycopg.connect(DSN)


def carrega_ticks(cur) -> pd.DataFrame:
    """Ticks crus do bloco limpo. `flags_tick` decide o lado sem inferência."""
    cur.execute(f"""
        select ts, last, volume, flags_tick,
               case when (flags_tick & 96) = 96 then 0
                    when (flags_tick & 32) > 0 then 1
                    when (flags_tick & 64) > 0 then -1
                    else 0 end as lado
        from tick
        where symbol=%s and ts >= %s and ts < %s
          and last is not null and volume > 0
        order by ts, time_msc
    """, (SIMB, f"{DIA} {H_INI}", f"{DIA} {H_FIM}"))
    df = pd.DataFrame(cur.fetchall(),
                      columns=["ts", "last", "volume", "flags", "lado"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert("America/Sao_Paulo")
    return df


def carrega_book(cur) -> pd.DataFrame:
    """Snapshots do book, um por timestamp, com bid/ask/profundidade no topo.

    ATENÇÃO ao ladder deste MT5: o BID vem em `nivel` 0..4 (0 = topo) e o ASK
    em 5..9 (5 = topo). O `nivel=0` NÃO é o topo do ask — essa suposição deu
    ask nulo em 100% dos snapshots na primeira versão. Por isso o topo do ask
    é `min(preco)` do lado 1, não `nivel=0`.
    """
    cur.execute(f"""
        select ts,
               max(case when lado=2 then preco end) as bid,
               min(case when lado=1 then preco end) as ask,
               sum(case when lado=2 then volume else 0 end) as q_bid,
               sum(case when lado=1 then volume else 0 end) as q_ask,
               max(case when lado=2 and nivel=0 then volume else 0 end) as q_bid0,
               max(case when lado=1 and nivel=5 then volume else 0 end) as q_ask0
        from book
        where symbol=%s and ts >= %s and ts < %s
        group by ts order by ts
    """, (SIMB, f"{DIA} {H_INI}", f"{DIA} {H_FIM}"))
    df = pd.DataFrame(cur.fetchall(),
                      columns=["ts", "bid", "ask", "q_bid", "q_ask",
                               "q_bid0", "q_ask0"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert("America/Sao_Paulo")
    return df.dropna(subset=["bid", "ask"])


# ═══════════════════════════════════════════════ 1. barras
def barras_relogio(df: pd.DataFrame, seg: int) -> pd.DataFrame:
    """Barra por relógio: agrega tudo que caiu na janela de `seg` segundos."""
    g = df.set_index("ts").resample(f"{seg}s")
    out = g.agg(preco=("last", "last"), vol=("volume", "sum"),
                n=("last", "size")).dropna()
    return out[out["n"] > 0]


def barras_volume(df: pd.DataFrame, alvo: float) -> pd.DataFrame:
    """Barra de volume: fecha quando o acumulado atinge `alvo` contratos."""
    vol = df["volume"].to_numpy()
    preco = df["last"].to_numpy()
    ts = df["ts"].to_numpy()
    cum = np.cumsum(vol)
    # índice de fechamento de cada barra
    cortes = np.searchsorted(cum, np.arange(alvo, cum[-1], alvo))
    cortes = cortes[cortes < len(preco)]
    if len(cortes) < 2:
        return pd.DataFrame(columns=["preco", "vol", "n", "ts"])
    ini = np.r_[0, cortes[:-1] + 1]
    return pd.DataFrame({
        "ts": ts[cortes],
        "preco": preco[cortes],
        "vol": cum[cortes] - np.r_[0, cum[cortes[:-1]]],
        "n": cortes - ini + 1,
    })


def barras_tick(df: pd.DataFrame, n: int) -> pd.DataFrame:
    """Barra de tick: fecha a cada `n` negócios."""
    idx = np.arange(n - 1, len(df), n)
    d = df.iloc[idx]
    return pd.DataFrame({
        "ts": d["ts"].to_numpy(),
        "preco": d["last"].to_numpy(),
        "vol": df["volume"].rolling(n).sum().iloc[idx].to_numpy(),
        "n": n,
    })


def diagnostico_barras(nome: str, b: pd.DataFrame) -> dict:
    """Autocorrelação lag-1 e normalidade dos retornos da barra."""
    if len(b) < 30:
        return {"nome": nome, "n": len(b), "ac1": np.nan,
                "jb_p": np.nan, "kurt": np.nan, "sd": np.nan}
    r = np.diff(np.log(b["preco"].to_numpy()))
    r = r[np.isfinite(r)]
    if len(r) < 20:
        return {"nome": nome, "n": len(b), "ac1": np.nan,
                "jb_p": np.nan, "kurt": np.nan, "sd": np.nan}
    ac1 = float(np.corrcoef(r[:-1], r[1:])[0, 1])
    # Jarque-Bera: p alto = compatível com normal
    from scipy import stats
    jb = stats.jarque_bera(r)
    return {
        "nome": nome, "n": len(b),
        "ac1": round(ac1, 4),
        "jb_p": round(float(jb.pvalue), 6),
        "kurt": round(float(stats.kurtosis(r)), 2),
        "sd": round(float(np.std(r)) * 1e4, 2),   # em pontos-base
    }


# ═══════════════════════════════════════ 2. features + triple barrier
def monta_features(ticks: pd.DataFrame, book: pd.DataFrame,
                   barras: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por barra, com a microestrutura vigente naquele instante.

    `merge_asof` traz o último book ANTES do fechamento da barra — nunca o
    seguinte. Isso é o que impede vazamento de futuro nas features.
    """
    b = book.sort_values("ts").copy()
    b["mid"] = (b["bid"] + b["ask"]) / 2.0
    b["spread"] = b["ask"] - b["bid"]
    # microprice e skew L1
    tot0 = (b["q_bid0"] + b["q_ask0"]).replace(0, np.nan)
    b["imbalance"] = b["q_bid0"] / tot0
    b["microprice"] = b["imbalance"] * b["ask"] + (1 - b["imbalance"]) * b["bid"]
    tot = (b["q_bid"] + b["q_ask"]).replace(0, np.nan)
    b["book_skew"] = (b["q_bid"] - b["q_ask"]) / tot
    # OFI (Cont/Kukanov/Stoikov) sobre o topo
    b["dpb"] = b["bid"].diff()
    b["dpa"] = b["ask"].diff()
    b["dqb"] = b["q_bid0"].diff()
    b["dqa"] = b["q_ask0"].diff()
    dwb = np.where(b["dpb"] > 0, b["q_bid0"],
                   np.where(b["dpb"] == 0, b["dqb"], -b["q_bid0"].shift(1)))
    dwa = np.where(b["dpa"] > 0, -b["q_ask0"].shift(1),
                   np.where(b["dpa"] == 0, b["dqa"], b["q_ask0"]))
    b["ofi"] = pd.Series(dwb - dwa, index=b.index)
    # OFI normalizado pela profundidade média L1
    prof = ((b["q_bid0"] + b["q_ask0"]) / 2.0).replace(0, np.nan)
    b["ofi_norm"] = (b["ofi"] / prof).replace([np.inf, -np.inf], np.nan)

    # Volume Profile da sessão para Value Area
    poc, vah, val = volume_profile(ticks)

    feats = []
    ts_bar = pd.to_datetime(barras["ts"])
    for i, tsb in enumerate(ts_bar):
        # book vigente: último ANTES da barra (sem vazamento)
        sub = b[b["ts"] <= tsb]
        if sub.empty:
            continue
        row = sub.iloc[-1]
        # delta agressivo: janela da barra (do fechamento anterior até este)
        ini = ts_bar[i - 1] if i > 0 else tsb - pd.Timedelta(seconds=5)
        jan = ticks[(ticks["ts"] > ini) & (ticks["ts"] <= tsb)]
        comp = jan.loc[jan["lado"] > 0, "volume"].sum()
        vend = jan.loc[jan["lado"] < 0, "volume"].sum()
        feats.append({
            "ts": tsb,
            "preco": float(barras["preco"].iloc[i]),
            "ofi_norm_1s": row["ofi_norm"],
            "microprice_mid": row["microprice"] - row["mid"],
            "book_skew": row["book_skew"],
            "delta_agressao": comp - vend,
            "vol_compra": comp,
            "vol_venda": vend,
            "taxa_recomposicao": float(row["q_bid0"] + row["q_ask0"]),
            "spread": row["spread"],
            "dentro_va": float(val <= row["mid"] <= vah),
            "dist_poc": row["mid"] - poc,
            "dist_vah": row["mid"] - vah,
            "dist_val": row["mid"] - val,
        })
    return pd.DataFrame(feats)


def volume_profile(ticks: pd.DataFrame, bin_pts: int = TICK):
    """POC/VAH/VAL por contagem de volume, bin de 1 tick."""
    preco = (ticks["last"] / bin_pts).round() * bin_pts
    h = ticks.groupby(preco)["volume"].sum().sort_index()
    if h.empty:
        return np.nan, np.nan, np.nan
    poc = float(h.idxmax())
    total = h.sum()
    dentro = {poc}
    acum = h.loc[poc]
    lo, hi = h.index.get_loc(poc), h.index.get_loc(poc)
    idx = list(h.index)
    while acum < 0.70 * total and (lo > 0 or hi < len(idx) - 1):
        abaixo = h.iloc[lo - 1] if lo > 0 else -1
        acima = h.iloc[hi + 1] if hi < len(idx) - 1 else -1
        if acima >= abaixo:
            hi += 1
            acum += acima
            dentro.add(idx[hi])
        else:
            lo -= 1
            acum += abaixo
            dentro.add(idx[lo])
    return poc, float(max(dentro)), float(min(dentro))


def triple_barrier(f: pd.DataFrame, alvo=TB_ALVO, stop=TB_STOP,
                   horizonte_s=TB_HORIZONTE_S) -> pd.DataFrame:
    """Rótulo {-1, 0, +1} por barreira tocada primeiro.

    +1 alvo batido, -1 stop batido, 0 horizonte esgotado.
    Usa somente PREÇO FUTURO para rotular — nunca features.
    """
    preco = f["preco"].to_numpy()
    ts = pd.to_datetime(f["ts"]).to_numpy()
    y = np.zeros(len(preco), dtype=int)
    t_saida = np.full(len(preco), np.nan)
    for i in range(len(preco)):
        fim = ts[i] + np.timedelta64(horizonte_s, "s")
        j = i + 1
        while j < len(preco) and ts[j] <= fim:
            d = preco[j] - preco[i]
            if d >= alvo:
                y[i], t_saida[i] = 1, j
                break
            if d <= stop:
                y[i], t_saida[i] = -1, j
                break
            j += 1
        else:
            if j < len(preco):
                t_saida[i] = j
    return pd.DataFrame({"y": y, "t_saida": t_saida}, index=f.index)


# ═══════════════════════════════════════════════ 3. modelos
FEATURES = ["ofi_norm_1s", "microprice_mid", "book_skew", "delta_agressao",
            "vol_compra", "vol_venda", "taxa_recomposicao", "spread",
            "dentro_va", "dist_poc", "dist_vah", "dist_val"]


def separa_treino_teste(f: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Split TEMPORAL com embargo. Nunca aleatório."""
    n = len(f)
    corte = int(n * TREINO_FRAC)
    ts = pd.to_datetime(f["ts"])
    fim_treino = ts.iloc[corte - 1]
    inicio_teste = fim_treino + pd.Timedelta(seconds=EMBARGO_S)
    tr = np.where(ts <= fim_treino)[0]
    te = np.where(ts >= inicio_teste)[0]
    return tr, te


def avalia(nome, y_true, y_pred, retornos, mask_long=None):
    from sklearn.metrics import confusion_matrix, precision_score
    cm = confusion_matrix(y_true, y_pred, labels=[-1, 0, 1])
    prec = precision_score(y_true, y_pred, labels=[1, -1],
                           average=None, zero_division=0)
    # expectativa líquida: opera só quando o modelo diz +1 (long)
    sinais = np.where(y_pred == 1)[0]
    if len(sinais):
        pnl = retornos[sinais] - CUSTO_ROUND_TRIP
        exp = float(np.mean(pnl))
        total = float(np.sum(pnl))
        win = float(np.mean(pnl > 0) * 100)
    else:
        exp = total = win = np.nan
    print(f"\n  {nome}")
    print(f"    matriz (linhas=real, cols=previsto; ordem -1,0,+1):")
    for linha in cm:
        print(f"      {linha}")
    print(f"    precisão classe +1: {prec[0]:.3f} | classe -1: {prec[1]:.3f}")
    print(f"    sinais long: {len(sinais)}")
    print(f"    expectativa líquida: {exp:+.2f} pts/trade "
          f"(bruto {exp + CUSTO_ROUND_TRIP if not np.isnan(exp) else np.nan:+.2f})")
    print(f"    total: {total:+.1f} pts | acerto: {win:.1f}%")
    return {"nome": nome, "n_sinais": len(sinais), "exp": exp,
            "total": total, "acerto": win}


# ═══════════════════════════════════════════════════════════ main
def main() -> int:
    print("=" * 72)
    print(f"EXPERIMENTO ML MICROESTRUTURA — {DIA} {H_INI}–{H_FIM}")
    print("=" * 72)

    cur = conecta().cursor()
    ticks = carrega_ticks(cur)
    book = carrega_book(cur)
    print(f"\ndados: {len(ticks):,} ticks | {len(book):,} snapshots de book")
    print(f"período: {ticks['ts'].min()} → {ticks['ts'].max()}")
    print(f"volume total: {ticks['volume'].sum():,.0f} contratos")

    # ---------------- 1. BARRAS ----------------
    print("\n" + "─" * 72)
    print("1. BARRAS DE INFORMAÇÃO vs. RELÓGIO FIXO")
    print("─" * 72)
    amostras = []
    for seg in (5, 15):
        amostras.append((f"relógio {seg}s", barras_relogio(ticks, seg)))
    for v in (500, 1500):
        amostras.append((f"volume {v}", barras_volume(ticks, v)))
    amostras.append(("tick 100", barras_tick(ticks, 100)))

    linhas = [diagnostico_barras(nome, b) for nome, b in amostras]
    tab = pd.DataFrame(linhas)
    print(f"\n{'tipo':<14}{'barras':>8}{'AC(1)':>9}{'JB p':>10}{'curtose':>10}{'sd(bp)':>10}")
    for r in linhas:
        print(f"{r['nome']:<14}{r['n']:>8,}{r['ac1']:>9.4f}"
              f"{r['jb_p']:>10.3f}{r['kurt']:>10.2f}{r['sd']:>10.2f}")
    print("\n  AC(1) perto de 0 = menos memória (mais perto de ruído branco)")
    print("  JB p > 0,05 = compatível com normal | curtose 0 = normal")

    # ---------------- 2. FEATURES + TRIPLE BARRIER ----------------
    print("\n" + "─" * 72)
    print("2. FEATURES + TRIPLE BARRIER (alvo +30 / stop −20 / horizonte 60 s)")
    print("─" * 72)
    # usa barras de volume 500: mais estáveis que relógio para ML
    b500 = dict(amostras)["volume 500"]
    print(f"\nbarras de volume 500: {len(b500):,}")

    f = monta_features(ticks, book, b500)
    tb = triple_barrier(f)
    f = pd.concat([f, tb], axis=1).dropna(subset=FEATURES + ["y"])
    print(f"linhas após limpar NaN: {len(f):,}")
    print(f"distribuição do rótulo: "
          f"alvo={int((f['y']==1).sum()):,} | "
          f"stop={int((f['y']==-1).sum()):,} | "
          f"neutro={int((f['y']==0).sum()):,}")

    tr, te = separa_treino_teste(f)
    print(f"split temporal: treino={len(tr):,} | teste={len(te):,} "
          f"(embargo {EMBARGO_S}s)")
    print(f"  treino: {f['ts'].iloc[tr[0]]} → {f['ts'].iloc[tr[-1]]}")
    print(f"  teste : {f['ts'].iloc[te[0]]} → {f['ts'].iloc[te[-1]]}")

    X = f[FEATURES].to_numpy(dtype=float)
    y = f["y"].to_numpy()
    # retorno realizado até a barreira, para a expectativa líquida
    ret = np.zeros(len(f))
    for i in range(len(f)):
        j = int(f["t_saida"].iloc[i]) if not np.isnan(f["t_saida"].iloc[i]) else i
        if j > i:
            ret[i] = f["preco"].iloc[j] - f["preco"].iloc[i]

    from sklearn.preprocessing import StandardScaler
    sc = StandardScaler().fit(X[tr])
    Xtr, Xte = sc.transform(X[tr]), sc.transform(X[te])

    # ---------------- 3. MODELOS ----------------
    print("\n" + "─" * 72)
    print("3. MODELOS — AVALIAÇÃO FORA DA AMOSTRA")
    print("─" * 72)
    resultados = []

    # Baseline 1: L1 logístico (só classes binárias alvo vs resto)
    from sklearn.linear_model import LogisticRegression
    y_tr_bin = (y[tr] == 1).astype(int)
    y_te_bin = (y[te] == 1).astype(int)
    lr = LogisticRegression(penalty="l1", solver="liblinear", C=0.1,
                            max_iter=1000, class_weight="balanced")
    lr.fit(Xtr, y_tr_bin)
    pred_lr = lr.predict(Xte)
    print("\n  BASELINE 1 — Regressão Logística L1 (alvo +1 vs resto)")
    print(f"    features não-zero: {int((lr.coef_ != 0).sum())} de {len(FEATURES)}")
    ranking_lr = sorted(zip(FEATURES, lr.coef_[0]), key=lambda x: -abs(x[1]))
    print("    top 8 por |coef|:")
    for nome, c in ranking_lr[:8]:
        print(f"      {nome:<22} {c:+.4f}")
    # converte para o espaço {-1,0,+1}: prediz long onde modelo diz 1
    pred_full = np.where(pred_lr == 1, 1, 0)
    res_lr = avalia("Logística L1 (long)", y[te], pred_full, ret[te])
    resultados.append(res_lr)

    # Baseline 2: LightGBM raso como meta-labeling
    import lightgbm as lgb
    m = lgb.LGBMClassifier(max_depth=3, n_estimators=100, learning_rate=0.05,
                           num_leaves=7, min_child_samples=30,
                           subsample=0.8, colsample_bytree=0.8,
                           class_weight="balanced", verbose=-1, random_state=42)
    m.fit(Xtr, y_tr_bin)
    pred_lgb = m.predict(Xte)
    print("\n  BASELINE 2 — LightGBM raso (meta-labeling sobre eventos)")
    imp = sorted(zip(FEATURES, m.feature_importances_), key=lambda x: -x[1])
    print("    top 8 por importância:")
    for nome, v in imp[:8]:
        print(f"      {nome:<22} {v:>6.0f}")
    pred_full2 = np.where(pred_lgb == 1, 1, 0)
    res_lgb = avalia("LightGBM raso (long)", y[te], pred_full2, ret[te])
    resultados.append(res_lgb)

    # ---------------- VEREDITO ----------------
    print("\n" + "=" * 72)
    print("RESUMO FORA DA AMOSTRA")
    print("=" * 72)
    print(f"{'modelo':<26}{'sinais':>8}{'exp pts':>10}{'total':>10}{'acerto':>9}")
    for r in resultados:
        print(f"{r['nome']:<26}{r['n_sinais']:>8,}{r['exp']:>+10.2f}"
              f"{r['total']:>+10.1f}{r['acerto']:>8.1f}%")
    print(f"\ncusto considerado: {CUSTO_ROUND_TRIP} pts por round trip")
    print("ATENÇÃO: um único dia. Sem replicação, estes números são hipótese.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
