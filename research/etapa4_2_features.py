"""ETAPA 4.2 — Variaveis de microestrutura do book + teste incremental.

O QUE CONSTROI
    Por instante de observacao (tick i), alinhado ao ultimo snapshot <= ts:

    QoS          queue imbalance no topo: (vbid - vask) / (vbid + vask)
    dQbid/dQask  variacao da profundidade do topo vs snapshot anterior
    consumo_rel  fracao do volume executado sobre a profundidade do topo
    reposicao    reaparecimento de volume no topo nos 5 snapshots seguintes
    ofi_aprox    Order Flow Imbalance aproximado entre snapshots
    eff          deslocamento |dpreco| / volume executado na janela
    dpoc/dhvn/dlv > distancias as referencias do Volume Profile

O QUE NAO CONSTROI
    Separacao execucao vs cancelamento por evento (impossivel sem id de ordem).
    OFI "verdadeiro" — nao temos eventos de add/cancel identificados. O que
    sai daqui e `ofi_aprox`, declarado como aproximacao de 1a ordem.

ANTI-LOOK-AHEAD
    Toda variavel usa snapshots com ts <= ts do tick. O retorno e medido
    depois e nunca alimenta as features.

FONTE ... wbl-db (book, book_delta_v2, tick), WINZ26
JANELA .. 16, 17, 18/11/2026 (16/11 so entra como referencia historica)
SAIDA ... /tmp/etapa4_features.parquet
"""
import os
import sys
from collections import defaultdict

import numpy as np
import pandas as pd
import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18")
SAIDA = "/tmp/etapa4_features.parquet"

BAD_INI = "2026-11-18 14:45:00-03"
BAD_FIM = "2026-11-18 14:46:15-03"

HORIZONTES = (20, 60, 300)
PREGAO = (10, 17)
JAN_FLUXO_S = 3.0

# declarados ANTES de ver retorno
P = {
    "janela_fluxo_s": JAN_FLUXO_S,
    "janela_repo_s": 0.5,
    "eff_lookback": 10,      # snapshots para medir reposicao
}


def conecta():
    return psycopg.connect(DSN, connect_timeout=5)


print("=" * 78)
print("ETAPA 4.2 — construindo features de microestrutura")
print("=" * 78)
print(f"\nparametros: {P}")

cn = conecta()

# ─────────────────────────────────────────────── tick
print("\n[1/4] carregando tick...")
tick = pd.read_sql(f"""
  select (ts at time zone '{TZ}')::date as dia, ts, last as preco, volume, lado_inferido
  from tick
  where symbol = %(sym)s and volume > 0 and last > 0
    and (last::bigint %% 5) = 0
    and not (ts between %(bi)s and %(bf)s)
    and (ts at time zone '{TZ}')::date = any(%(dias)s::date[])
  order by ts""", cn, params={"sym": SYM, "bi": BAD_INI, "bf": BAD_FIM, "dias": list(DIAS)})
print(f"      {len(tick):,} ticks")

# ─────────────────────────────────────────────── book topo + nivel 1
print("[2/4] carregando book (topo e profundidade)...")
book = pd.read_sql(f"""
  select (ts at time zone '{TZ}')::date as dia, ts,
    max(volume) filter (where lado=2 and nivel=0) as vbid0,
    max(volume) filter (where lado=1 and nivel=0) as vask0,
    max(volume) filter (where lado=2 and nivel=1) as vbid1,
    max(volume) filter (where lado=1 and nivel=1) as vask1,
    sum(volume) filter (where lado=2) as vbid_all,
    sum(volume) filter (where lado=1) as vask_all,
    max(preco)  filter (where lado=2 and nivel=0) as pbid,
    min(preco)  filter (where lado=1 and nivel=0) as pask
  from book
  where symbol = %(sym)s
    and not (ts between %(bi)s and %(bf)s)
    and (ts at time zone '{TZ}')::date = any(%(dias)s::date[])
  group by 1,2 order by ts""",
  cn, params={"sym": SYM, "bi": BAD_INI, "bf": BAD_FIM, "dias": list(DIAS)})
print(f"      {len(book):,} snapshots")

# ─────────────────────────────────────────────── delta_v2 agregado por snapshot
print("[3/4] carregando book_delta_v2 agregado...")
dv = pd.read_sql(f"""
  select (ts at time zone '{TZ}')::date as dia, ts, lado,
    sum(case when evento='vol_down' then delta else 0 end) as removido,
    sum(case when evento='vol_up'   then delta else 0 end) as adicionado,
    count(*) filter (where evento='vol_down') as n_down,
    count(*) filter (where evento='vol_up') as n_up
  from book_delta_v2
  where symbol = %(sym)s
    and not (ts between %(bi)s and %(bf)s)
    and (ts at time zone '{TZ}')::date = any(%(dias)s::date[])
  group by 1,2,3 order by ts""",
  cn, params={"sym": SYM, "bi": BAD_INI, "bf": BAD_FIM, "dias": list(DIAS)})
print(f"      {len(dv):,} linhas (ts,lado)")

dvp = dv.pivot_table(index=["dia", "ts"], columns="lado",
                     values=["removido", "adicionado", "n_down", "n_up"],
                     aggfunc="sum").fillna(0)
dvp.columns = [f"{a}_{'bid' if b == 2 else 'ask'}" for a, b in dvp.columns]
dvp = dvp.reset_index()

cn.close()

# ─────────────────────────────────────────────── merges
print("[4/4] alinhando tick ao snapshot anterior (sem look-ahead)...")
book = book.sort_values("ts").reset_index(drop=True)
dvp = dvp.sort_values("ts").reset_index(drop=True)

# variacao da profundidade entre snapshots consecutivos
for col in ("vbid0", "vask0", "vbid1", "vask1", "vbid_all", "vask_all"):
    book[f"d_{col}"] = book[col].diff()

book = book.merge(dvp.drop(columns=["dia"]), on="ts", how="left")

# reposicao: volume do topo agora vs 5 snapshots atras (no proprio book)
book["repo_bid"] = (book["vbid0"] - book["vbid0"].shift(5)) / book["vbid0"].shift(5).replace(0, np.nan)
book["repo_ask"] = (book["vask0"] - book["vask0"].shift(5)) / book["vask0"].shift(5).replace(0, np.nan)

tick = tick.sort_values("ts").reset_index(drop=True)
df = pd.merge_asof(tick, book, on="ts", direction="backward",
                   tolerance=pd.Timedelta("2s"), suffixes=("", "_bk"))
df = df.dropna(subset=["vbid0", "vask0"])
print(f"      {len(df):,} ticks com book anterior <=2s")

# ─────────────────────────────────────────────── features
print("\ncalculando features...")

# queue imbalance
df["qos"] = (df["vbid0"] - df["vask0"]) / (df["vbid0"] + df["vask0"]).replace(0, np.nan)

# spread
df["spread"] = df["pask"] - df["pbid"]

# variacao relativa da profundidade
df["d_qbid_rel"] = df["d_vbid0"] / df["vbid0"].replace(0, np.nan)
df["d_qask_rel"] = df["d_vask0"] / df["vask0"].replace(0, np.nan)

# profundidade total
df["depth_all"] = df["vbid_all"] + df["vask_all"]

# eficiencia e fluxo: rolling por tempo (3 s)
df = df.set_index("ts")
dpreco = df["preco"].diff()
vol = df["volume"]
delta_est = np.where(df["lado_inferido"] > 0, df["volume"],
                     np.where(df["lado_inferido"] < 0, -df["volume"], 0.0))
df["delta_est"] = delta_est

jan = f"{int(P['janela_fluxo_s'] * 1000)}ms"
df["vol_3s"] = vol.rolling(jan).sum()
df["delta_3s"] = df["delta_est"].rolling(jan).sum()
df["dpreco_3s"] = df["preco"].rolling(jan).apply(lambda x: x.iloc[-1] - x.iloc[0], raw=False)
df["eff_3s"] = (df["dpreco_3s"].abs() / df["vol_3s"].replace(0, np.nan))

# consumo relativo: volume executado / profundidade do topo
df["consumo_rel"] = df["volume"] / df["vbid0"].where(df["lado_inferido"] < 0, df["vask0"]).replace(0, np.nan)

# reposicao: o topo recupera volume nos snapshots seguintes?
# reposicao ja vem do book no merge_asof
df = df.reset_index()

# OFI aproximado (1a ordem): dq_bid - dq_ask no topo
# OFI classico usa eventos de bid/ask. Sem evento identificado, usamos a
# variacao liquida do topo como proxy — DECLARADO como aproximacao.
df["ofi_aprox"] = df["d_vbid0"].fillna(0) - df["d_vask0"].fillna(0)

# ─────────────────────────────────────────────── referencias do Volume Profile
print("calculando referencias de Volume Profile (D-1 congelado)...")


def zonas(ticks_sub):
    vol = ticks_sub.groupby("preco")["volume"].sum()
    if vol.empty:
        return None
    precos = list(vol.index)
    total = vol.sum()
    poc = vol.idxmax()
    media = total / len(precos)
    meta = total * 0.70
    acum = vol[poc]
    lo = hi = precos.index(poc)
    while acum < meta and (lo > 0 or hi < len(precos) - 1):
        vb = vol[precos[lo - 1]] if lo > 0 else -1
        va = vol[precos[hi + 1]] if hi < len(precos) - 1 else -1
        if va >= vb and hi < len(precos) - 1:
            hi += 1
            acum += vol[precos[hi]]
        elif lo > 0:
            lo -= 1
            acum += vol[precos[lo]]
        else:
            break
    hvn, lvn = [], []
    for i in range(3, len(precos) - 3):
        v = vol.iloc[i]
        esq = [vol.iloc[i - k] for k in (1, 2, 3)]
        dir_ = [vol.iloc[i + k] for k in (1, 2, 3)]
        if v >= 2.0 * media and all(v > x for x in esq + dir_):
            if ((esq[0] > esq[1] > esq[2]) and (dir_[0] > dir_[1] > dir_[2])) or v >= 3.0 * media:
                hvn.append(precos[i])
        if v <= 0.4 * media and all(v < x for x in esq + dir_):
            if ((esq[0] < esq[1] < esq[2]) and (dir_[0] < dir_[1] < dir_[2])) or v <= 0.2 * media:
                lvn.append(precos[i])
    return {"poc": poc, "val": precos[lo], "vah": precos[hi],
            "hvn": hvn, "lvn": lvn}


refs = {}
for d in DIAS:
    sub = df[df["dia"].astype(str) == d]
    if not sub.empty:
        refs[str(d)] = zonas(sub)

print("  referencias:")
for d in DIAS:
    z = refs.get(d)
    if z:
        print(f"    {d}: POC={z['poc']:.0f} HVN={len(z['hvn'])} LVN={len(z['lvn'])}")
    else:
        print(f"    {d}: SEM REFERENCIA (sub vazio)")

# aplicar referencia de D-1
df["poc_ref"] = np.nan
df["dist_poc"] = np.nan
df["dist_hvn"] = np.nan
df["dist_lvn"] = np.nan
df["dia"] = df["dia"].astype(str)

for k in range(1, len(DIAS)):
    d, dref = DIAS[k], DIAS[k - 1]
    z = refs.get(dref)
    if not z:
        print(f"  [pulado] {d} sem referencia de {dref}")
        continue
    m = df["dia"] == d
    df.loc[m, "poc_ref"] = z["poc"]
    df.loc[m, "dist_poc"] = (df.loc[m, "preco"] - z["poc"]).abs()
    if z["hvn"]:
        df.loc[m, "dist_hvn"] = df.loc[m, "preco"].apply(
            lambda p: min(abs(p - h) for h in z["hvn"]))
    if z["lvn"]:
        df.loc[m, "dist_lvn"] = df.loc[m, "preco"].apply(
            lambda p: min(abs(p - l) for l in z["lvn"]))

# ─────────────────────────────────────────────── retornos futuros
print("calculando retornos futuros (medidos DEPOIS, nao alimentam features)...")
precos = df["preco"].values
for h in HORIZONTES:
    fwd = np.full(len(precos), np.nan)
    if len(precos) > h:
        fwd[:-h] = precos[h:] - precos[:-h]
    df[f"ret_{h}"] = fwd

# ─────────────────────────────────────────────── filtro pregao
df["hora"] = df["ts"].dt.tz_convert(TZ).dt.hour
df = df[(df["hora"] >= PREGAO[0]) & (df["hora"] < PREGAO[1])].copy()

print(f"\nlinhas finais no pregao: {len(df):,}")
print(f"por dia: {df.groupby('dia').size().to_dict()}")

cols = ["dia", "ts", "preco", "volume", "lado_inferido", "delta_est",
        "qos", "spread", "d_qbid_rel", "d_qask_rel", "depth_all",
        "vol_3s", "delta_3s", "eff_3s", "consumo_rel", "repo_bid", "repo_ask",
        "ofi_aprox", "dist_poc", "dist_hvn", "dist_lvn",
        "ret_20", "ret_60", "ret_300"]
df[cols].to_parquet(SAIDA, index=False)
print(f"\n{SAIDA}")

print("\ncobertura das features (nao-nulos):")
for c in cols[5:21]:
    n = df[c].notna().sum()
    print(f"  {c:12s} {n:>8,}  ({100*n/len(df):>5.1f}%)")
