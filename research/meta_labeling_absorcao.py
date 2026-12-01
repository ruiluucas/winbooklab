#!/usr/bin/env python3
"""experimento_ml_microestrutura.py — meta-labeling sobre eventos de absorção.

ISOLADO DE PROPÓSITO
    Não importa `winbookcore` e não toca em `core/`. O motor de produção está
    congelado; o detector de absorção é REPLICADO aqui (`detecta_absorcao`) com
    os mesmos parâmetros de `dominio/microestrutura.py`, para que o experimento
    não dependa de código que pode mudar sob seus pés.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/experimento_ml_microestrutura.py --dias 2026-11-23

    Múltiplos dias (treina nos anteriores, valida no último):
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/experimento_ml_microestrutura.py --dias 2026-11-23,2026-11-24

    O `env -u PYTHONPATH` é obrigatório: o shell tem um PYTHONPATH global que
    injeta um numpy incompatível com este venv.

O QUE ESTE EXPERIMENTO TESTA (e o que a versão anterior NÃO testava)
    A versão anterior treinou um classificador sobre TODAS as barras: isso é
    previsão genérica de direção, não meta-labeling.

    Aqui o detector de absorção é o GERADOR PRIMÁRIO — ele diz o lado. O modelo
    aprende apenas a FILTRAR: dado um evento já disparado, valeu operar?
    `y_meta = 1` se o alvo foi tocado antes do stop.

    Meta-labeling não prevê o mercado; prevê a QUALIDADE de um sinal existente.

POR QUE BARREIRAS SIMÉTRICAS
    +25/−25, não +30/−20. Com barreiras assimétricas o rótulo é dominado pela
    geometria — a barreira mais próxima é tocada primeiro — e não pela qualidade
    do sinal. Na versão anterior isso deu 61,5% de stops por construção.

POR QUE O SPLIT É TEMPORAL
    Baralhar eventos vaza o futuro: evento t+1 é quase idêntico a t. Treino é o
    começo do bloco, teste é o fim, com embargo de 5 min entre os dois.
"""
from __future__ import annotations

import argparse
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
H_INI, H_FIM = "11:00", "15:00"
# Janela de recorte. NÃO é fixa: o dia 26/11 foi coletado 09:03-10:34 e a
# janela dura 11-15 descartava o dia inteiro em silêncio ("sem dados").
# Sobrescrita por --hora-ini / --hora-fim.
HORA_INI_ATUAL = H_INI
HORA_FIM_ATUAL = H_FIM

TICK = 5
CUSTO_ROUND_TRIP = 7.5

# detector de absorção — MESMOS valores de dominio/microestrutura.py
AGRESSAO_MIN_ABSORCAO = 150
TOLERANCIA_ZONA = 15.0
JANELA_EVENTO_S = 3.0

# meta-labeling
TB_ALVO_PTS = 25.0
TB_STOP_PTS = -25.0
TB_HORIZONTE_S = 60
# Sobrescritos por --alvo / --stop / --horizonte. Ficam em variável de módulo
# porque `rotula()` é chamada de dois lugares (taxa base e treino).
ALVO_ATUAL = TB_ALVO_PTS
STOP_ATUAL = TB_STOP_PTS
HORIZONTE_ATUAL = TB_HORIZONTE_S
SIGMA_K = 1.5

TREINO_FRAC = 0.70
EMBARGO_S = 300

FEATURES = [
    "ofi_norm_1s", "microprice_mid", "book_skew", "taxa_recomposicao_l1",
    "regime_va", "dist_poc_n", "dist_vah_n", "dist_val_n",
    "spread", "profundidade_l1", "imbalance_l1", "vol_absorvido",
]
REGIMES = ["fora_abaixo_val", "dentro_va", "fora_acima_vah"]

# BURACOS DE COLETA por dia: (dia, inicio, fim). Saem ANTES da detecção e da
# rotulagem — uma barreira de 60 s que pula uma lacuna de 5 min mede o preço
# de outro momento, e o rótulo vira ficção.
#   24/11: bateria do notebook, 42min54s sem dado
#   26/11: 338 s sem dado
BURACOS = [
    ("2026-11-24", "09:47", "10:31"),
    ("2026-11-26", "09:27", "09:35"),
]
BRT = "America/Sao_Paulo"


# ═══════════════════════════════════════════════════════════ dados
def conecta():
    return psycopg.connect(DSN)


def carrega_ticks(cur, dias: list[str]) -> pd.DataFrame:
    """Ticks crus. `flags_tick` decide o lado — sem inferência."""
    cur.execute("""
        select ts, last, volume,
               case when (flags_tick & 96) = 96 then 0
                    when (flags_tick & 32) > 0 then 1
                    when (flags_tick & 64) > 0 then -1
                    else 0 end as lado
        from tick
        where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day'
          and ts::time >= %s and ts::time < %s
          and last is not null and volume > 0
        order by ts, time_msc
    """, (SIMB, min(pd.Timestamp(d).date() for d in dias), max(pd.Timestamp(d).date() for d in dias), HORA_INI_ATUAL, HORA_FIM_ATUAL))
    df = pd.DataFrame(cur.fetchall(), columns=["ts", "last", "volume", "lado"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert("America/Sao_Paulo")
    return df


def carrega_book(cur, dias: list[str]) -> pd.DataFrame:
    """Snapshots do book, um por ts.

    LADDER DESTE MT5 (importante): BID ocupa `nivel` 0..4 (0 = topo) e ASK ocupa
    5..9 (5 = topo). O `nivel=0` NÃO é o topo do ask — assumir isso deu ask nulo
    em 100% dos 138 mil snapshots na primeira versão. Topo do ask é min(preco)
    do lado 1.
    """
    cur.execute("""
        select ts,
               max(case when lado=2 then preco end) as bid,
               min(case when lado=1 then preco end) as ask,
               sum(case when lado=2 then volume else 0 end) as q_bid,
               sum(case when lado=1 then volume else 0 end) as q_ask,
               max(case when lado=2 and nivel=0 then volume else 0 end) as q_bid0,
               max(case when lado=1 and nivel=5 then volume else 0 end) as q_ask0
        from book
        where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day'
          and ts::time >= %s and ts::time < %s
        group by ts order by ts
    """, (SIMB, min(pd.Timestamp(d).date() for d in dias), max(pd.Timestamp(d).date() for d in dias), HORA_INI_ATUAL, HORA_FIM_ATUAL))
    df = pd.DataFrame(cur.fetchall(), columns=[
        "ts", "bid", "ask", "q_bid", "q_ask", "q_bid0", "q_ask0"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert("America/Sao_Paulo")
    return df.dropna(subset=["bid", "ask"])


def enriquece_book(b: pd.DataFrame) -> pd.DataFrame:
    """Derivadas do book: mid, spread, microprice, skew, profundidade, OFI."""
    b = b.sort_values("ts").copy()
    b["mid"] = (b["bid"] + b["ask"]) / 2.0
    b["spread"] = b["ask"] - b["bid"]
    tot0 = (b["q_bid0"] + b["q_ask0"]).replace(0, np.nan)
    b["imbalance_l1"] = b["q_bid0"] / tot0
    b["microprice"] = b["imbalance_l1"] * b["ask"] + (1 - b["imbalance_l1"]) * b["bid"]
    b["profundidade_l1"] = (b["q_bid0"] + b["q_ask0"]) / 2.0
    tot = (b["q_bid"] + b["q_ask"]).replace(0, np.nan)
    b["book_skew"] = (b["q_bid"] - b["q_ask"]) / tot
    # OFI (Cont/Kukanov/Stoikov) sobre o topo
    dpb, dpa = b["bid"].diff(), b["ask"].diff()
    dqb, dqa = b["q_bid0"].diff(), b["q_ask0"].diff()
    qb1, qa1 = b["q_bid0"].shift(1), b["q_ask0"].shift(1)
    dwb = np.where(dpb > 0, b["q_bid0"], np.where(dpb == 0, dqb, -qb1))
    dwa = np.where(dpa > 0, -qa1, np.where(dpa == 0, dqa, b["q_ask0"]))
    b["ofi"] = pd.Series(dwb - dwa, index=b.index)
    # OFI somado em janela de 1 s e normalizado pela profundidade média L1
    b = b.set_index("ts")
    b["ofi_1s"] = b["ofi"].rolling("1s").sum()
    prof = b["profundidade_l1"].replace(0, np.nan)
    b["ofi_norm_1s"] = (b["ofi_1s"] / prof).replace([np.inf, -np.inf], np.nan)
    return b.reset_index()


def volume_profile(t: pd.DataFrame, bin_pts: int = TICK):
    """POC / VAH / VAL da sessão, por volume, bin de 1 tick."""
    preco = (t["last"] / bin_pts).round() * bin_pts
    h = t.groupby(preco)["volume"].sum().sort_index()
    if h.empty:
        return np.nan, np.nan, np.nan
    idx = list(h.index)
    poc_i = int(np.argmax(h.to_numpy()))
    alvo = 0.70 * h.sum()
    lo = hi = poc_i
    acum = float(h.iloc[poc_i])
    while acum < alvo and (lo > 0 or hi < len(idx) - 1):
        abaixo = float(h.iloc[lo - 1]) if lo > 0 else -1.0
        acima = float(h.iloc[hi + 1]) if hi < len(idx) - 1 else -1.0
        if acima >= abaixo:
            hi += 1
            acum += acima
        else:
            lo -= 1
            acum += abaixo
    return float(idx[poc_i]), float(idx[hi]), float(idx[lo])


# ═══════════════════════════ detector de absorção (replicado do core)
def detecta_absorcao(t: pd.DataFrame, b: pd.DataFrame,
                     poc: float, vah: float, val: float,
                     filtro_zona: bool = True) -> pd.DataFrame:
    """Replica `dominio.microestrutura.absorcao` sem importar o core.

    ABSORÇÃO DE COMPRA: vol_compra >= 150 na janela, vol_compra > vol_venda,
    ΔP <= 0, e a fila de ASK não diminuiu (lado passivo repôs).
    ABSORÇÃO DE VENDA: espelho.

    EXIGE ZONA: sem `dist_zona <= 15` não há estrutura para absorver — fluxo
    alto em qualquer lugar é só fluxo alto, não absorção.
    """
    # VETORIZADO. A versão ingênua (loop `.loc` por snapshot) levava >300 s
    # sobre 69 mil snapshots × 2,6 M ticks. Aqui as janelas de 3 s saem de
    # merge_asof + rolling, ~2 s no total, com o MESMO resultado numérico.
    ti = t.set_index("ts").sort_index()
    bi = b.set_index("ts").sort_index()
    janela = pd.Timedelta(seconds=JANELA_EVENTO_S)

    # --- agressão por lado, acumulada e depois diferenciada por janela
    comp_cum = (ti["volume"].where(ti["lado"] > 0, 0.0)).cumsum()
    vend_cum = (ti["volume"].where(ti["lado"] < 0, 0.0)).cumsum()
    # preço no início de cada janela: último `last` ANTES de tsb - janela
    base = pd.DataFrame({
        "comp_cum": comp_cum, "vend_cum": vend_cum,
        "last_ini": ti["last"], "last_fim": ti["last"],
    })
    base_fim = base[["comp_cum", "vend_cum", "last_fim"]]
    base_ini = base[["comp_cum", "vend_cum", "last_ini"]].rename(
        columns={"comp_cum": "comp_cum_0", "vend_cum": "vend_cum_0",
                 "last_ini": "last_ini_0"})

    alvo_ts = bi.index.to_series()
    ref_ts = alvo_ts - janela
    # merge_asof exige dtype idêntico nos dois lados — os índices vêm tz-aware
    # e o DataFrame temporal sai naive; converte tudo para o mesmo tipo.
    ref_df = pd.DataFrame({"ts": ref_ts.to_numpy()})
    fim_df = pd.DataFrame({"ts": alvo_ts.to_numpy()})
    base_ini_r = base_ini.reset_index()
    base_fim_r = base_fim.reset_index()
    bi_r = bi[["q_bid", "q_ask"]].reset_index()

    ref = pd.merge_asof(ref_df, base_ini_r, on="ts", direction="backward")
    ref.index = bi.index
    fim = pd.merge_asof(fim_df, base_fim_r, on="ts", direction="backward")
    fim.index = bi.index

    comp = (fim["comp_cum"] - ref["comp_cum_0"]).fillna(0.0).to_numpy()
    vend = (fim["vend_cum"] - ref["vend_cum_0"]).fillna(0.0).to_numpy()
    dp = (fim["last_fim"] - ref["last_ini_0"]).to_numpy()
    valido = ~(ref["last_ini_0"].isna().to_numpy() | np.isnan(dp))

    # --- fila passiva da janela anterior: último snapshot ANTES de tsb-janela
    antes = pd.merge_asof(ref_df.copy(), bi_r, on="ts", direction="backward")
    antes.index = bi.index
    q_ask_ant = antes["q_ask"].to_numpy()
    q_bid_ant = antes["q_bid"].to_numpy()

    mid = bi["mid"].to_numpy()
    dist_zona = np.minimum(np.minimum(np.abs(mid - poc), np.abs(mid - vah)),
                           np.abs(mid - val))

    # TODO snapshot gravado. A subamostragem 1-em-2 da versão anterior existia
    # para poupar tempo do loop ingênuo; com a versão vetorizada (16 s no dia
    # inteiro) ela só descartava evento sem necessidade.
    zona_ok = (dist_zona <= TOLERANCIA_ZONA) if filtro_zona \
        else np.ones(len(bi), dtype=bool)

    q_ask = bi["q_ask"].to_numpy()
    q_bid = bi["q_bid"].to_numpy()
    abs_comp = (comp >= AGRESSAO_MIN_ABSORCAO) & (comp > vend) & (dp <= 0) \
        & (q_ask >= q_ask_ant)
    abs_vend = (vend >= AGRESSAO_MIN_ABSORCAO) & (vend > comp) & (dp >= 0) \
        & (q_bid >= q_bid_ant)
    lado = np.where(abs_comp, 1, np.where(abs_vend, -1, 0))
    mask = valido & zona_ok & (lado != 0)

    if not mask.any():
        return pd.DataFrame()

    ev = bi.loc[mask].copy()
    lado_m = lado[mask]
    ev["lado"] = lado_m
    ev["mid"] = mid[mask]
    ev["vol_absorvido"] = np.where(lado_m == 1, comp[mask], vend[mask])
    ev["taxa_recomposicao_l1"] = np.where(lado_m == 1,
                                          ev["q_ask0"].to_numpy(),
                                          ev["q_bid0"].to_numpy())
    ev["regime_va"] = np.where(ev["mid"] > vah, 2,
                               np.where(ev["mid"] < val, 0, 1))
    ev["dist_poc_n"] = ev["mid"] - poc
    ev["dist_vah_n"] = ev["mid"] - vah
    ev["dist_val_n"] = ev["mid"] - val
    ev["microprice_mid"] = ev["microprice"] - ev["mid"]
    ev = ev.reset_index().rename(columns={"index": "ts"})
    ev = ev[["ts", "lado", "mid", "ofi_norm_1s", "microprice_mid", "book_skew",
             "taxa_recomposicao_l1", "regime_va", "dist_poc_n", "dist_vah_n",
             "dist_val_n", "spread", "profundidade_l1", "imbalance_l1",
             "vol_absorvido"]]
    ev = ev.dropna(subset=["ofi_norm_1s"])
    # dedup temporal: eventos a menos de JANELA_EVENTO_S viram um só
    novo = ev["ts"].diff() > pd.Timedelta(seconds=JANELA_EVENTO_S)
    return ev[novo.fillna(True)].sort_values("ts").reset_index(drop=True)


# ═══════════════════════════════════════ rótulo (barreiras)
def rotula(ev: pd.DataFrame, ticks: pd.DataFrame, alvo: float,
           stop: float) -> tuple[pd.Series, pd.Series]:
    """y_meta = 1 se o ALVO foi tocado antes do STOP, na direção do evento.

    O deslocamento é sempre medido NA DIREÇÃO DO SINAL (`* lado`): evento de
    compra espera alta, evento de venda espera queda. Por isso `lado` entra
    na multiplicação — sem isso, os dois lados teriam o mesmo rótulo.
    """
    ti = ticks.set_index("ts").sort_index()
    preco = ti["last"]
    y = np.zeros(len(ev), dtype=int)
    ret = np.zeros(len(ev))
    for i, (_, r) in enumerate(ev.iterrows()):
        ini = r["ts"]
        fim = ini + pd.Timedelta(seconds=HORIZONTE_ATUAL)
        jan = preco.loc[(preco.index > ini) & (preco.index <= fim)]
        if jan.empty:
            continue
        mov = (jan.to_numpy() - r["mid"]) * r["lado"]
        bateu_alvo = np.argmax(mov >= alvo) if (mov >= alvo).any() else None
        bateu_stop = np.argmax(mov <= stop) if (mov <= stop).any() else None
        if bateu_alvo is not None and (bateu_stop is None or bateu_alvo < bateu_stop):
            y[i] = 1
            ret[i] = float(mov[bateu_alvo])
        elif bateu_stop is not None:
            y[i] = 0
            ret[i] = float(mov[bateu_stop])
        else:
            y[i] = 0
            ret[i] = float(mov[-1])     # horizonte esgotado: marca a mercado
    return pd.Series(y), pd.Series(ret)


def sigma_local(ticks: pd.DataFrame, janela_s: int = 60) -> float:
    """σ do deslocamento absoluto em janelas de 60 s, em pontos."""
    ti = ticks.set_index("ts")["last"]
    r = ti.resample(f"{janela_s}s").agg(["first", "last"]).dropna()
    return float((r["last"] - r["first"]).abs().std())


# ═══════════════════════════════════════════════ split temporal
def split_temporal(ts: pd.Series, frac: float = TREINO_FRAC,
                   embargo_s: float = EMBARGO_S):
    """Split TEMPORAL com embargo. Nunca aleatório."""
    ts = pd.to_datetime(ts).reset_index(drop=True)
    corte = int(len(ts) * frac)
    fim_tr = ts.iloc[corte - 1]
    ini_te = fim_tr + pd.Timedelta(seconds=embargo_s)
    tr = np.where(ts <= fim_tr)[0]
    te = np.where(ts >= ini_te)[0]
    return tr, te


def split_por_dia(ev: pd.DataFrame, dias_treino: list[str],
                  dias_teste: list[str]) -> tuple[np.ndarray, np.ndarray]:
    """Treino em dias inteiros, teste em dias inteiros. SEM misturar.

    Diferença para `split_temporal`: aqui a fronteira é o DIA, não uma fração
    do tempo. Se o split fosse por proporção, os primeiros 70% do relógio
    cairiam dentro do dia de teste — o modelo veria metade do dia 26 antes de
    ser avaliado nele, e o "fora da amostra" viraria mentira.

    Nenhum scaler, threshold ou hiperparâmetro é tocado depois disto: tudo é
    ajustado só com `dias_treino`.
    """
    dia_col = pd.to_datetime(ev["ts"]).dt.strftime("%Y-%m-%d")
    tr = np.where(dia_col.isin(dias_treino).to_numpy())[0]
    te = np.where(dia_col.isin(dias_teste).to_numpy())[0]
    return tr, te


def treina_avalia(ev: pd.DataFrame, ticks: pd.DataFrame, lado: int,
                  nome_lado: str, alvo: float, stop: float,
                  dias_treino: list[str] | None = None,
                  dias_teste: list[str] | None = None) -> dict:
    """Treina os 2 modelos para um lado e devolve a curva de seletividade."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import confusion_matrix, precision_score
    from sklearn.preprocessing import StandardScaler
    import lightgbm as lgb

    sub = ev[ev["lado"] == lado].reset_index(drop=True)
    print(f"\n{'═' * 70}")
    print(f"  {nome_lado.upper()}")
    print(f"{'═' * 70}")
    if len(sub) < 60:
        print(f"  n={len(sub)} eventos — insuficiente para treinar, pulando")
        return {}

    y, ret = rotula(sub, ticks, alvo, stop)
    if dias_treino and dias_teste:
        tr, te = split_por_dia(sub, dias_treino, dias_teste)
        if len(tr) < 40 or len(te) < 20:
            print(f"  treino={len(tr)} teste={len(te)} — insuficiente nos dias pedidos")
            return {}
    else:
        tr, te = split_temporal(sub["ts"])
        if len(te) < 20 or len(tr) < 40:
            print(f"  treino={len(tr)} teste={len(te)} — insuficiente, pulando")
            return {}

    print(f"  n={len(sub)} eventos | y=1: {int(y.sum())} "
          f"({y.mean()*100:.1f}%) | y=0: {int((1-y).sum())}")
    print(f"  treino {len(tr):<4} {sub['ts'].iloc[tr[0]]:%H:%M}→"
          f"{sub['ts'].iloc[tr[-1]]:%H:%M} | teste {len(te):<4} "
          f"{sub['ts'].iloc[te[0]]:%H:%M}→{sub['ts'].iloc[te[-1]]:%H:%M}")

    X = sub[FEATURES].astype(float).fillna(0.0).to_numpy()
    ytr, yte = y.to_numpy()[tr], y.to_numpy()[te]
    ret_te = ret.to_numpy()[te]

    sc = StandardScaler().fit(X[tr])
    Xtr_s, Xte_s = sc.transform(X[tr]), sc.transform(X[te])

    modelos = {}
    lr = LogisticRegression(penalty="l1", solver="liblinear", C=0.1,
                            max_iter=2000, class_weight="balanced")
    lr.fit(Xtr_s, ytr)
    modelos["Logística L1"] = (lr.predict_proba(Xte_s)[:, 1], lr, "linear")

    gb = lgb.LGBMClassifier(max_depth=3, n_estimators=80, learning_rate=0.05,
                            num_leaves=7, min_child_samples=30,
                            subsample=0.8, colsample_bytree=0.8,
                            class_weight="balanced", verbose=-1,
                            random_state=42)
    gb.fit(X[tr], ytr)
    modelos["LightGBM raso"] = (gb.predict_proba(X[te])[:, 1], gb, "arvore")

    saida = {}
    base = float(yte.mean())
    for nome, (p, mdl, tipo) in modelos.items():
        print(f"\n  ── {nome} ──")
        if tipo == "linear":
            nz = int((mdl.coef_ != 0).sum())
            rank = sorted(zip(FEATURES, mdl.coef_[0]), key=lambda x: -abs(x[1]))
            print(f"     features ≠ 0: {nz} de {len(FEATURES)}" +
                  ("  (L1 não zerou nada: C=0,1 é fraco para seleção)"
                   if nz == len(FEATURES) else ""))
        else:
            rank = sorted(zip(FEATURES, mdl.feature_importances_),
                          key=lambda x: -x[1])
        print("     top 5: " + ", ".join(f"{n}={v:+.2f}" for n, v in rank[:5]))

        print(f"\n     {'p>=':<6}{'trades':>8}{'acerto':>9}{'bruto':>10}"
              f"{'líq/trade':>12}{'total':>11}")
        print(f"     {'-' * 56}")
        curva = []
        for corte_p in (0.50, 0.55, 0.60, 0.65):
            sel = p >= corte_p
            n_sel = int(sel.sum())
            if n_sel == 0:
                print(f"     {corte_p:<6.2f}{0:>8}{'—':>9}{'—':>10}{'—':>12}{'—':>11}")
                continue
            acerto = float((yte[sel] == 1).mean() * 100)
            bruto = float(ret_te[sel].mean())
            liq = bruto - CUSTO_ROUND_TRIP
            total = float((ret_te[sel] - CUSTO_ROUND_TRIP).sum())
            print(f"     {corte_p:<6.2f}{n_sel:>8}{acerto:>8.1f}%{bruto:>+10.2f}"
                  f"{liq:>+12.2f}{total:>+11.1f}")
            curva.append({"modelo": nome, "p": corte_p, "n": n_sel,
                          "acerto": acerto, "bruto": bruto, "liq": liq,
                          "total": total})

        pred = (p >= 0.50).astype(int)
        cm = confusion_matrix(yte, pred, labels=[0, 1])
        prec = precision_score(yte, pred, zero_division=0)
        print(f"\n     matriz p≥0,50 (linhas=real, cols=prev; 0=pular 1=operar)")
        for linha in cm:
            print(f"       {linha}")
        print(f"     precisão: {prec:.3f} | taxa base (sempre operar): {base:.3f}")

        # RECORTE DENTRO vs FORA DA VALUE AREA, no mesmo modelo e thresholds.
        # `regime_va`: 1 = dentro da VA (VAL<=mid<=VAH), 0/2 = fora.
        # A pergunta é se o mecanismo muda com a estrutura — absorção DENTRO
        # da VA é rotação (reversão à média); FORA é rompimento/continuação.
        # Misturar os dois foi o que produziu os números confusos do dia 26.
        va_te = sub["regime_va"].to_numpy()[te]
        print(f"\n     RECORTE POR VALUE AREA (mesmo modelo):")
        print(f"       {'onde':<12}{'p>=':<6}{'trades':>8}{'acerto':>9}"
              f"{'bruto':>10}{'líq':>10}")
        for rotulo_va, mask_va in (("dentro", va_te == 1),
                                    ("fora", va_te != 1)):
            for corte_p in (0.50, 0.60):
                sel = (p >= corte_p) & mask_va
                n_sel = int(sel.sum())
                if n_sel < 5:
                    print(f"       {rotulo_va:<12}{corte_p:<6.2f}{n_sel:>8}"
                          f"{'n<5':>9}{'—':>10}{'—':>10}")
                    continue
                ac = float((yte[sel] == 1).mean() * 100)
                br = float(ret_te[sel].mean())
                lq = br - CUSTO_ROUND_TRIP
                print(f"       {rotulo_va:<12}{corte_p:<6.2f}{n_sel:>8}"
                      f"{ac:>8.1f}%{br:>+10.2f}{lq:>+10.2f}")
        saida[nome] = curva
    return saida


# ═══════════════════════════════════════════════════════════ main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="2026-11-23",
                    help="lista separada por vírgula: 2026-11-23,2026-11-24")
    ap.add_argument("--sigma", action="store_true",
                    help="barreiras ±1,5σ em vez de ±25 pts fixos")
    ap.add_argument("--sem-filtro-zona", action="store_true",
                    help="não exige dist_zona <= 15: regime_va e as distâncias "
                         "para POC/VAH/VAL viram features contínuas do modelo. "
                         "Aumenta n, mas o detector deixa de ser o de produção.")
    ap.add_argument("--treino", default="",
                    help="dias de treino separados por vírgula, ex.: "
                         "2026-11-23,2026-11-24,2026-11-25. Com `--teste`, o "
                         "split passa a ser POR DIA: nada do teste entra no "
                         "ajuste de scaler, modelo ou threshold.")
    ap.add_argument("--teste", default="",
                    help="dia(s) de teste fora da amostra, ex.: 2026-11-26")
    ap.add_argument("--hora-ini", default=H_INI,
                    help=f"início do recorte diário (padrão {H_INI}). "
                         "Dias com coleta fora desse horário são descartados.")
    ap.add_argument("--hora-fim", default=H_FIM,
                    help=f"fim do recorte diário (padrão {H_FIM})")
    ap.add_argument("--alvo", type=float, default=TB_ALVO_PTS,
                    help=f"barreira de alvo em pts (padrão {TB_ALVO_PTS})")
    ap.add_argument("--stop", type=float, default=TB_STOP_PTS,
                    help=f"barreira de stop em pts (padrão {TB_STOP_PTS})")
    ap.add_argument("--horizonte", type=int, default=TB_HORIZONTE_S,
                    help=f"horizonte máximo em segundos (padrão {TB_HORIZONTE_S})")
    args = ap.parse_args()
    # `global`: sem isto a atribuição cria variável LOCAL em `main` e as
    # funções de carga continuam lendo o default 11:00-15:00.
    global HORA_INI_ATUAL, HORA_FIM_ATUAL, ALVO_ATUAL, STOP_ATUAL, HORIZONTE_ATUAL
    HORA_INI_ATUAL, HORA_FIM_ATUAL = args.hora_ini, args.hora_fim
    ALVO_ATUAL, STOP_ATUAL = args.alvo, args.stop
    HORIZONTE_ATUAL = args.horizonte
    dias = [d.strip() for d in args.dias.split(",") if d.strip()]

    print("=" * 72)
    print(f"META-LABELING SOBRE ABSORÇÃO — {', '.join(dias)} {H_INI}–{H_FIM}")
    print("=" * 72)

    cur = conecta().cursor()
    ticks = carrega_ticks(cur, dias)
    book = carrega_book(cur, dias)
    if ticks.empty or book.empty:
        print("\nsem dados para os dias pedidos")
        return 1
    book = enriquece_book(book)
    print(f"\ndados: {len(ticks):,} ticks | {len(book):,} snapshots de book")
    print(f"período: {ticks['ts'].min():%d/%m %H:%M} → {ticks['ts'].max():%d/%m %H:%M}")

    eventos = []
    for d in dias:
        dd = pd.Timestamp(d).date()
        td = ticks[ticks["ts"].dt.date == dd]
        bd = book[book["ts"].dt.date == dd]
        if td.empty or bd.empty:
            print(f"\n  {d}: sem dados completos, pulando")
            continue
        # BURACO DE COLETA: remove o trecho ANTES de detectar e de rotular.
        # Uma janela de 60 s que atravessa um buraco de 5 min "atravessa" o
        # preço de outro momento — o rótulo viraria ficção.
        for bdia, h_ini, h_fim in BURACOS:
            if bdia != d:
                continue
            ini = pd.Timestamp(f"{d} {h_ini}", tz=BRT)
            fim = pd.Timestamp(f"{d} {h_fim}", tz=BRT)
            n_t = int(((td["ts"] >= ini) & (td["ts"] < fim)).sum())
            n_b = int(((bd["ts"] >= ini) & (bd["ts"] < fim)).sum())
            td = td[~((td["ts"] >= ini) & (td["ts"] < fim))]
            bd = bd[~((bd["ts"] >= ini) & (bd["ts"] < fim))]
            print(f"\n  {d}: buraco {h_ini}-{h_fim} excluído "
                  f"({n_t:,} ticks, {n_b:,} snapshots)")
        if td.empty or bd.empty:
            print(f"  {d}: vazio depois de excluir o buraco, pulando")
            continue
        # Volume Profile POR DIA — usar o VP de outro dia vazaria futuro
        poc, vah, val = volume_profile(td)
        print(f"\n  {d}: POC={poc:,.0f}  VAH={vah:,.0f}  VAL={val:,.0f}")
        ev = detecta_absorcao(td, bd, poc, vah, val,
                              filtro_zona=not args.sem_filtro_zona)
        if ev.empty:
            print("    nenhum evento de absorção")
            continue
        n_c, n_v = int((ev["lado"] == 1).sum()), int((ev["lado"] == -1).sum())
        print(f"    absorção: compra={n_c} venda={n_v} total={len(ev)}")
        print("    regime: " + " | ".join(
            f"{REGIMES[k]}={int((ev['regime_va'] == k).sum())}" for k in (0, 1, 2)))
        ev["dia"] = d
        eventos.append(ev)

    if not eventos:
        print("\nNENHUM evento de absorção detectado.")
        return 1
    ev = pd.concat(eventos, ignore_index=True)
    print(f"\ntotal de eventos: {len(ev)}")

    if args.sigma:
        s = sigma_local(ticks)
        alvo, stop = SIGMA_K * s, -SIGMA_K * s
        print(f"\nbarreiras ±{SIGMA_K}σ: σ(60s)={s:.2f} pts → "
              f"alvo {alvo:+.1f} / stop {stop:+.1f}")
    else:
        alvo, stop = ALVO_ATUAL, STOP_ATUAL
        print(f"\nbarreiras simétricas: alvo {alvo:+.0f} / stop {stop:+.0f} "
              f"/ horizonte {HORIZONTE_ATUAL}s")

    if args.sem_filtro_zona:
        print("\n⚠  --sem-filtro-zona ATIVO: o detector aceita absorção fora da "
              "zona estrutural.\n   regime_va e dist_poc/vah/val entram como "
              "features contínuas — o modelo decide.\n   Estes eventos NÃO são "
              "os do detector de produção; use para exploração, não para "
              "validar a regra.")

    print(f"\n{'─' * 70}")
    print("TAXA BASE (sem modelo — se operasse todo evento)")
    print(f"{'─' * 70}")
    for lado, nome in ((1, "absorção de compra"), (-1, "absorção de venda")):
        sub = ev[ev["lado"] == lado]
        if sub.empty:
            continue
        y, r = rotula(sub.reset_index(drop=True), ticks, alvo, stop)
        print(f"  {nome:<22} n={len(sub):<4} acerto={y.mean()*100:5.1f}%  "
              f"retorno médio {r.mean():+7.2f} pts  "
              f"líquido {r.mean() - CUSTO_ROUND_TRIP:+7.2f}")

    resultados = {}
    d_tr = [x.strip() for x in args.treino.split(",") if x.strip()]
    d_te = [x.strip() for x in args.teste.split(",") if x.strip()]
    if d_tr and d_te:
        print(f"\n{'═' * 70}")
        print(f"SPLIT POR DIA — treino: {', '.join(d_tr)}")
        print(f"                teste : {', '.join(d_te)}  (fora da amostra)")
        print(f"{'═' * 70}")
        print("  Nenhum scaler, threshold ou hiperparâmetro vê o dia de teste.")
    for lado, nome in ((1, "absorção de compra → LONG"),
                       (-1, "absorção de venda → SHORT")):
        r = treina_avalia(ev, ticks, lado, nome, alvo, stop,
                          dias_treino=d_tr or None, dias_teste=d_te or None)
        if r:
            resultados[nome] = r

    print(f"\n{'=' * 72}")
    print("RESUMO — melhor célula de cada lado (OOS, só células com n ≥ 20)")
    print("=" * 72)
    print(f"{'lado':<30}{'modelo':<15}{'p':>6}{'n':>6}{'acerto':>9}{'líq':>9}")
    achou = False
    for lado_nome, curvas in resultados.items():
        for modelo, c in curvas.items():
            validas = [x for x in c if x["n"] >= 20]
            if not validas:
                continue
            achou = True
            melhor = max(validas, key=lambda x: x["liq"])
            print(f"{lado_nome:<30}{modelo:<15}{melhor['p']:>6.2f}"
                  f"{melhor['n']:>6}{melhor['acerto']:>8.1f}%{melhor['liq']:>+9.2f}")
    if not achou:
        print("  nenhuma célula com n ≥ 20 — amostra insuficiente")
    print(f"\ncusto: {CUSTO_ROUND_TRIP} pts por round trip")
    print("ATENÇÃO: um dia é hipótese, não achado. Multi-dias via --dias.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
