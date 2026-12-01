#!/usr/bin/env python3
"""motor_v2_microestrutura.py — sensores normalizados + 3 máquinas de estado.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/motor_v2_microestrutura.py --dias 2026-11-23,2026-11-24,2026-11-25,2026-11-26

    O `env -u PYTHONPATH` é obrigatório: o shell tem um PYTHONPATH global que
    injeta um numpy incompatível com este venv.

POR QUE ESTE ARQUIVO EXISTE
    A v1 media ESTADO do book (quantos lotes há no topo, qual o skew). Nenhuma
    feature media DINÂMICA — a que velocidade a fila repõe. Absorção com fôlego
    curto e absorção com reposição contínua pareciam iguais.

    A v1 foi encerrada com precisão = taxa base em todo corte, e sem nenhum
    resultado que superasse o controle de drift (ver FASE_V1_ENCERRAMENTO.md).

    Aqui ficam os 4 sensores e as 3 máquinas de estado da v2, em `research/`.
    NADA vai para `core/` antes de bater o controle.

DISCIPLINA DESTE ARQUIVO
    - Todo número sai AO LADO do controle pareado (mesmo dia, mesmo horário,
      mesma direção, mesma barreira). Número sozinho não é resultado.
    - Buraco de coleta sai ANTES de calcular qualquer coisa.
    - Nenhum limiar é ajustado olhando o resultado dos 4 dias.

ESTRUTURA DO BOOK NESTE MT5 (medido)
    BID  -> nivel 0..4   (0 = topo, 4 = 4º nível)
    ASK  -> nivel 5..9   (5 = topo, 9 = 4º nível)
    Assumir `nivel=0` como topo dos dois lados dá ask nulo em 100% dos snapshots.
"""
from __future__ import annotations

import argparse
import os
from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd
import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.getenv("WBL_RESEARCH_DSN") or \
    "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"
SIMB = "WINZ26"
BRT = timezone(timedelta(hours=-3))
CUSTO = 7.5
TICK = 5.0

BURACOS = {
    "2026-11-24": ("09:47", "10:31"),
    "2026-11-26": ("09:27", "09:35"),
}

# ── sensores ─────────────────────────────────────────────────────────────
JANELA_AGRESSAO_S = 2.0      # janela curta de agressão
JANELA_Z_S = 15 * 60         # mediana/MAD móvel do regime
Z_ALTO = 2.0                 # "agressão anormal" (z acima disto)
IMPACTO_BAIXO_PCT = 35       # impacto_preco abaixo deste percentil do dia
IMPACTO_ALTO_PCT = 70
RELOAD_POSITIVO = 0.0
DESACELERA = 0.5             # agressão caiu a <50% do pico = desacelerou

# ── estruturas ───────────────────────────────────────────────────────────
# 50 pts e NÃO 15. Medido no dia 26: a distância mínima ao POC/VAH/VAL tem
# p5 = 45 pts e p50 = 572 — o perfil é achatado, e uma tolerância de 15 pts
# cobria 1,6% dos segundos, o que zerava o gatilho de absorção por construção.
# 50 pts cobre 5,4% e ainda é "no nível" em relação à amplitude do dia.
# Isto é desenho, decidido ANTES de ver qualquer resultado dos gatilhos.
TOL_ESTRUTURA = 50.0

# ── trava espacial ───────────────────────────────────────────────────────
COOLDOWN_FAIXA = 35.0
COOLDOWN_S = 180.0
COOLDOWN_AFROUXA = 50.0

# ── barreiras ────────────────────────────────────────────────────────────
ALVO_PTS = 50.0
STOP_TECNICO = 25.0
HORIZONTE_S = 240            # 180–300 s, meio da faixa pedida
N_CONTROLE = 30
SEMENTE = 20261126


# ═══════════════════════════════════════════════════════════ dados
def conecta():
    return psycopg.connect(DSN)


def carrega_ticks(cur, dia: str) -> pd.DataFrame:
    cur.execute("""
        select ts, last, volume,
               case when (flags_tick & 96) = 96 then 0
                    when (flags_tick & 32) > 0 then 1
                    when (flags_tick & 64) > 0 then -1
                    else 0 end lado
        from tick
        where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day' and last is not null and volume > 0
        order by ts, time_msc
    """, (SIMB, dia, dia))
    df = pd.DataFrame(cur.fetchall(), columns=["ts", "last", "volume", "lado"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(BRT)
    return df


def carrega_book(cur, dia: str) -> pd.DataFrame:
    """Um registro por (ts, lado, nivel). Ladder: BID 0..4, ASK 5..9."""
    cur.execute("""
        select ts, lado, nivel, preco, volume
        from book where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day'
          and ((lado = 2 and nivel between 0 and 4)
               or (lado = 1 and nivel between 5 and 9))
        order by ts
    """, (SIMB, dia, dia))
    df = pd.DataFrame(cur.fetchall(),
                      columns=["ts", "lado", "nivel", "preco", "volume"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(BRT)
    df["volume"] = df["volume"].astype(float)
    return df


def recorta_buraco(df: pd.DataFrame, dia: str) -> pd.DataFrame:
    if dia not in BURACOS:
        return df
    h0, h1 = BURACOS[dia]
    ini = pd.Timestamp(f"{dia} {h0}", tz=BRT)
    fim = pd.Timestamp(f"{dia} {h1}", tz=BRT)
    return df[~((df["ts"] >= ini) & (df["ts"] < fim)).to_numpy()]


# ═══════════════════════════════════════════ 1. SENSORES
def monta_sensores(ticks: pd.DataFrame, book_pivot: pd.DataFrame) -> pd.DataFrame:
    """Sensores por segundo, sobre a grade do book.

    `book_pivot` já vem com índice = ts e colunas bid0..bid4, ask0..ask4.
    """
    b = book_pivot.sort_index()

    # --- mid, microprice, spread
    b["bid"] = b["bid0"]
    b["ask"] = b["ask0"]
    b["mid"] = (b["bid"] + b["ask"]) / 2.0
    b["spread"] = b["ask"] - b["bid"]

    # --- OFI normalizado (topo)
    dpb, dpa = b["bid"].diff(), b["ask"].diff()
    dqb, dqa = b["qbid0"].diff(), b["qask0"].diff()
    qb1, qa1 = b["qbid0"].shift(1), b["qask0"].shift(1)
    dwb = np.where(dpb > 0, b["qbid0"], np.where(dpb == 0, dqb, -qb1))
    dwa = np.where(dpa > 0, -qa1, np.where(dpa == 0, dqa, b["qask0"]))
    ofi = pd.Series(dwb - dwa, index=b.index)
    prof = ((b["qbid0"] + b["qask0"]) / 2.0).replace(0, np.nan)
    b["ofi_norm"] = (ofi / prof).replace([np.inf, -np.inf], np.nan)

    # --- microprice - mid
    tot0 = (b["qbid0"] + b["qask0"]).replace(0, np.nan)
    imb = b["qbid0"] / tot0
    micro = imb * b["ask"] + (1 - imb) * b["bid"]
    b["delta_microprice"] = micro - b["mid"]

    # --- agressão por segundo: volume e contagem, por lado
    # O book é indexado por timestamp COM microssegundos (ex.: 09:03:04.181475),
    # então o resample do tick precisa ser truncado ao segundo — senão o
    # reindex nunca casa e a agressão fica 0 em 100% das linhas (medido).
    t = ticks.set_index("ts")
    comp = t.loc[t["lado"] > 0, "volume"].resample("1s").sum()
    vend = t.loc[t["lado"] < 0, "volume"].resample("1s").sum()
    idx_seg = b.index.floor("s")
    b["vol_compra"] = pd.Series(comp.reindex(idx_seg).to_numpy(),
                                index=b.index).fillna(0.0)
    b["vol_venda"] = pd.Series(vend.reindex(idx_seg).to_numpy(),
                               index=b.index).fillna(0.0)
    b["vol_agressor"] = b["vol_compra"] + b["vol_venda"]

    # janela curta de 2 s (rolante, por segundo)
    w = int(JANELA_AGRESSAO_S)
    b["agr_2s_c"] = b["vol_compra"].rolling(w, min_periods=1).sum()
    b["agr_2s_v"] = b["vol_venda"].rolling(w, min_periods=1).sum()
    b["agr_2s"] = b["agr_2s_c"] + b["agr_2s_v"]

    # --- z_agressao: mediana e MAD MÓVEL de 15 min
    n = int(JANELA_Z_S)
    med = b["agr_2s"].rolling(n, min_periods=60).median()
    desvio = (b["agr_2s"] - med).abs()
    mad = desvio.rolling(n, min_periods=60).median()
    # 1,4826 = fator de consistência para distribuição normal
    b["z_agressao"] = ((b["agr_2s"] - med) / (1.4826 * mad.replace(0, np.nan)))

    # --- impacto_preco: quanto o preço andou POR CONTRATO agredido.
    # Usar o percentil do dia como limiar exige que a métrica separe casos;
    # metade dos segundos tem Δ=0 (preço parado), o que empatava todo mundo
    # em 0,0000 e fazia o limiar "baixo" virar zero — nenhum evento passava.
    # Aqui: |Δmid| na janela dividido pelo volume, e o piso é 1 tick/nível,
    # então "preço parado com volume alto" dá valor pequeno mas não zero.
    dp = b["mid"].diff().abs()
    dp_jan = dp.rolling(w, min_periods=1).sum()
    agr = b["agr_2s"].replace(0, np.nan)
    # pontos andados por 100 contratos agredidos — escala legível
    b["impacto_preco"] = ((dp_jan / agr) * 100.0).fillna(0.0)

    # --- reload_rate_l2: reposição nos 3 níveis de cada lado
    # Δ fila do lado passivo MENOS o volume que a agressão consumiu dele.
    # Absorção de compra: agressão compra bater no ASK; mede se o ASK repôs.
    dq_ask = (b[["qask0", "qask1", "qask2"]].sum(axis=1)).diff()
    dq_bid = (b[["qbid0", "qbid1", "qbid2"]].sum(axis=1)).diff()
    # compra agrediu o ask: reload positivo = fila do ask não caiu apesar disso
    b["reload_ask"] = (dq_ask + b["vol_compra"]).fillna(0.0)
    b["reload_bid"] = (dq_bid + b["vol_venda"]).fillna(0.0)

    # --- VWAP acumulado do dia (mesma correção de índice do tick)
    tp = (ticks["last"] * ticks["volume"]).cumsum()
    vv = ticks["volume"].cumsum()
    vwap = (tp / vv).to_numpy()
    vw = pd.Series(vwap, index=ticks["ts"])
    vw.index = vw.index.floor("s")
    vw = vw[~vw.index.duplicated(keep="last")]
    b["vwap"] = vw.reindex(b.index.floor("s")).to_numpy()

    return b[["mid", "bid", "ask", "spread", "ofi_norm", "delta_microprice",
              "vol_compra", "vol_venda", "agr_2s", "agr_2s_c", "agr_2s_v",
              "z_agressao", "impacto_preco", "reload_ask", "reload_bid",
              "qbid0", "qask0", "vwap"]]


def pivot_book(book: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por ts, com qbid0..2 e qask0..2 (topo de cada lado)."""
    b = book.copy()
    # normaliza: BID 0..4 -> 0..2 ; ASK 5..9 -> 0..2
    b["n"] = np.where(b["lado"] == 2, b["nivel"], b["nivel"] - 5)
    b = b[b["n"] <= 2]
    preco = b.pivot_table(index="ts", columns=["lado", "n"], values="preco",
                          aggfunc="max")
    vol = b.pivot_table(index="ts", columns=["lado", "n"], values="volume",
                        aggfunc="sum")
    out = pd.DataFrame(index=preco.index)
    for k in range(3):
        out[f"bid{k}"] = preco.get((2, k))
        out[f"qbid{k}"] = vol.get((2, k), 0.0)
        out[f"ask{k}"] = preco.get((1, k))
        out[f"qask{k}"] = vol.get((1, k), 0.0)
    out = out.dropna(subset=["bid0", "ask0"]).sort_index()
    out = out[out["ask0"] > out["bid0"]]
    return out.fillna(0.0)


# ═══════════════════════════════ 2. ESTRUTURAS (POC/VAH/VAL/VWAP)
def estruturas(ticks: pd.DataFrame):
    preco = np.round(ticks["last"].to_numpy() / TICK) * TICK
    h = pd.Series(ticks["volume"].to_numpy()).groupby(preco).sum().sort_index()
    idx = list(h.index)
    poc_i = int(np.argmax(h.to_numpy()))
    alvo = 0.70 * h.sum()
    lo = hi = poc_i
    acum = float(h.iloc[poc_i])
    while acum < alvo and (lo > 0 or hi < len(idx) - 1):
        ab = float(h.iloc[lo - 1]) if lo > 0 else -1.0
        ac = float(h.iloc[hi + 1]) if hi < len(idx) - 1 else -1.0
        if ac >= ab:
            hi += 1
            acum += ac
        else:
            lo -= 1
            acum += ab
    return float(idx[poc_i]), float(idx[hi]), float(idx[lo])


def _value_area(h: dict[float, float]) -> tuple[float, float, float] | None:
    """POC/VAH/VAL a partir de um histograma preço->volume. Puro."""
    if not h:
        return None
    idx = sorted(h)
    vols = [h[p] for p in idx]
    poc_i = int(np.argmax(vols))
    alvo = 0.70 * sum(vols)
    lo = hi = poc_i
    acum = vols[poc_i]
    while acum < alvo and (lo > 0 or hi < len(idx) - 1):
        ab = vols[lo - 1] if lo > 0 else -1.0
        ac = vols[hi + 1] if hi < len(idx) - 1 else -1.0
        if ac >= ab:
            hi += 1
            acum += ac
        else:
            lo -= 1
            acum += ab
    return float(idx[poc_i]), float(idx[hi]), float(idx[lo])


def estruturas_progressivas(ticks: pd.DataFrame):
    """Value Area CAUSAL: em cada segundo, só o volume até ali.

    LOOK-AHEAD QUE ISSO CORRIGE (auditoria 01/12/2026)
        `estruturas()` usa o dia inteiro. Como ela alimentava o gate de
        distância a estrutura em TODOS os gatilhos, cada disparo às 10h05 era
        condicionado a uma Value Area que só se conhece às 17h. Numa conta
        real, o operador às 10h05 tem outra POC — e o sinal seria diferente.
        Medir alpha assim é medir o futuro com nome de sinal.

    Complexidade: O(n_ticks × n_preços). `np.argmax` sobre o histograma vivo
    a cada tick é o gargalo; para 7 M ticks × ~200 níveis custa alguns
    segundos por dia, o que é aceitável num harness offline. O resultado vai
    em série alinhada ao índice de `ticks`.

    Devolve três `pd.Series` (poc, vah, val) com o índice de `ticks`.
    """
    preco = np.round(ticks["last"].to_numpy() / TICK) * TICK
    vol = ticks["volume"].to_numpy()

    hist: dict[float, float] = {}
    pocs = np.empty(len(preco), dtype=float)
    vahs = np.empty(len(preco), dtype=float)
    vals = np.empty(len(preco), dtype=float)

    for i in range(len(preco)):
        p = float(preco[i])
        hist[p] = hist.get(p, 0.0) + float(vol[i])
        r = _value_area(hist)
        pocs[i], vahs[i], vals[i] = r if r is not None else (np.nan,) * 3

    idx = ticks.index
    return (pd.Series(pocs, index=idx), pd.Series(vahs, index=idx),
            pd.Series(vals, index=idx))


def percentil_progressivo(serie: pd.Series, pct: float,
                          min_obs: int = 300) -> pd.Series:
    """Percentil CAUSAL: em cada segundo, o percentil do que já aconteceu.

    LOOK-AHEAD QUE ISSO CORRIGE (auditoria 01/12/2026)
        O limiar de impacto (`np.percentile` do dia) era usado como gate de
        absorção e sweep. Mesmo defeito de `estruturas()`: o limite de 10h é
        calculado com a distribuição das 17h.

        `min_obs` evita um p35 tirado de 20 observações no primeiro minuto —
        abaixo disso o limiar é NaN e o gatilho não arma (conservador e
        honesto: sem regime conhecido, não se dispara).
    """
    v = serie.replace([np.inf, -np.inf], np.nan).to_numpy(dtype=float)
    out = np.full(len(v), np.nan)
    vivos: list[float] = []
    for i, x in enumerate(v):
        if np.isfinite(x) and x > 0:
            vivos.append(float(x))
        if len(vivos) >= min_obs:
            out[i] = float(np.percentile(vivos, pct))
    return pd.Series(out, index=serie.index)


# ═══════════════════════════ 3. MÁQUINAS DE ESTADO
def gatilho_absorcao(s: pd.DataFrame, poc, vah, val, lim_imp_baixo):
    """ARMA: z alto + impacto baixo + reload positivo + perto de estrutura.
    DISPARA: agressão desacelerou E delta_microprice virou contra a agressão.

    CAUSAL (auditoria 01/12/2026): `poc`/`vah`/`val`/`lim_imp_baixo` recebem
    uma COLUNA de `s` (valor do instante) em vez de um escalar do dia. Escalar
    seria look-ahead: o gate de 10h05 usaria a Value Area das 17h.
    """
    def _no_instante(x, i):
        if hasattr(x, "iloc") and len(getattr(x, "values", ())) == len(s):
            return float(x.iloc[i])
        return float(x)

    ev = []
    armado_c = armado_v = None
    for i in range(len(s)):
        r = s.iloc[i]
        if not np.isfinite(r["z_agressao"]):
            continue
        _poc, _vah, _val = _no_instante(poc, i), _no_instante(vah, i), _no_instante(val, i)
        if not (np.isfinite(_poc) and np.isfinite(_vah) and np.isfinite(_val)):
            continue
        perto = min(abs(r["mid"] - _vah), abs(r["mid"] - _val),
                    abs(r["mid"] - _poc)) <= TOL_ESTRUTURA
        if not perto:
            armado_c = armado_v = None
            continue
        z_alto = r["z_agressao"] >= Z_ALTO
        _lim_b = _no_instante(lim_imp_baixo, i)
        imp_baixo = np.isfinite(_lim_b) and r["impacto_preco"] <= _lim_b

        # arma absorção de compra: compra agrediu, ask repôs
        if z_alto and imp_baixo and r["agr_2s_c"] > r["agr_2s_v"] \
                and r["reload_ask"] > RELOAD_POSITIVO:
            if armado_c is None:
                armado_c = (i, r["agr_2s_c"])
        # arma absorção de venda: venda agrediu, bid repôs
        if z_alto and imp_baixo and r["agr_2s_v"] > r["agr_2s_c"] \
                and r["reload_bid"] > RELOAD_POSITIVO:
            if armado_v is None:
                armado_v = (i, r["agr_2s_v"])

        # dispara compra: agressão caiu E microprice virou para baixo
        if armado_c is not None:
            i0, pico = armado_c
            if r["agr_2s_c"] <= DESACELERA * pico and r["delta_microprice"] < 0:
                ev.append({"ts": s.index[i], "lado": 1, "mid": r["mid"],
                           "gatilho": "absorcao", "i": i})
                armado_c = None
        if armado_v is not None:
            i0, pico = armado_v
            if r["agr_2s_v"] <= DESACELERA * pico and r["delta_microprice"] > 0:
                ev.append({"ts": s.index[i], "lado": -1, "mid": r["mid"],
                           "gatilho": "absorcao", "i": i})
                armado_v = None
    return ev


def gatilho_sweep(s: pd.DataFrame, poc, vah, val, lim_imp_alto):
    """ARMA: rompeu VAH/VAL com impacto alto (atravessou LVN).
    DISPARA: preço voltou para dentro da Value Area.

    CAUSAL (auditoria 01/12/2026): mesmo contrato de `gatilho_absorcao` —
    VAH/VAL e o percentil de impacto são lidos NO INSTANTE.
    """
    def _no_instante(x, i):
        if hasattr(x, "iloc") and len(getattr(x, "values", ())) == len(s):
            return float(x.iloc[i])
        return float(x)

    ev = []
    fora_desde = None
    for i in range(len(s)):
        r = s.iloc[i]
        mid = r["mid"]
        _vah, _val = _no_instante(vah, i), _no_instante(val, i)
        if not (np.isfinite(_vah) and np.isfinite(_val)):
            continue
        _lim_a = _no_instante(lim_imp_alto, i)
        imp_alto = np.isfinite(_lim_a) and r["impacto_preco"] >= _lim_a
        if fora_desde is None:
            if mid > _vah and imp_alto:
                fora_desde = (i, 1, mid)
            elif mid < _val and imp_alto:
                fora_desde = (i, -1, mid)
        else:
            i0, lado, p0 = fora_desde
            # devolveu para dentro: dispara CONTRA o rompimento
            if (lado == 1 and mid <= _vah) or (lado == -1 and mid >= _val):
                ev.append({"ts": s.index[i], "lado": -lado, "mid": mid,
                           "gatilho": "sweep", "i": i})
                fora_desde = None
            # não voltou em 10 min: desarma
            elif (s.index[i] - s.index[i0]).total_seconds() > 600:
                fora_desde = None
    return ev


def gatilho_exaustao(s: pd.DataFrame):
    """ARMA: agressão secou no extremo de pernada.
    DISPARA: fila oposta cresceu E primeira agressão contrária aparece.
    """
    ev = []
    armado = None
    for i in range(6, len(s)):
        r = s.iloc[i]
        if not np.isfinite(r["z_agressao"]):
            continue
        # perna de alta que secou: agressão compra caiu forte
        if r["agr_2s_c"] < DESACELERA * s["agr_2s_c"].iloc[max(0, i - 5):i].max():
            if armado is None:
                armado = (i, 1, r["qbid0"])     # alta exausta -> short
        elif r["agr_2s_v"] < DESACELERA * s["agr_2s_v"].iloc[max(0, i - 5):i].max():
            if armado is None:
                armado = (i, -1, r["qask0"])    # baixa exausta -> long
        if armado is not None:
            i0, lado, q0 = armado
            fila = r["qask0"] if lado == -1 else r["qbid0"]
            contra = r["agr_2s_v"] > r["agr_2s_c"] if lado == -1 \
                else r["agr_2s_c"] > r["agr_2s_v"]
            if fila > q0 and contra:
                ev.append({"ts": s.index[i], "lado": lado, "mid": r["mid"],
                           "gatilho": "exaustao", "i": i})
                armado = None
            elif (s.index[i] - s.index[i0]).total_seconds() > 300:
                armado = None
    return ev


def trava_espacial(ev: list) -> list:
    """Bloqueia disparo dentro de ±35 pts por 180 s, salvo afastamento >50."""
    saida = []
    ultimos = []
    for e in ev:
        bloqueado = False
        for ts0, px0 in ultimos:
            dt = (e["ts"] - ts0).total_seconds()
            if dt > COOLDOWN_S:
                continue
            if abs(e["mid"] - px0) > COOLDOWN_AFROUXA:
                continue
            if abs(e["mid"] - px0) <= COOLDOWN_FAIXA:
                bloqueado = True
                break
        if not bloqueado:
            saida.append(e)
            ultimos.append((e["ts"], e["mid"]))
            ultimos = [u for u in ultimos
                       if (e["ts"] - u[0]).total_seconds() <= COOLDOWN_S]
    return saida


def uma_posicao_por_vez(ev: list, precos: pd.DataFrame,
                        alvo: float = ALVO_PTS,
                        stop: float = STOP_TECNICO,
                        horizonte_s: float = HORIZONTE_S) -> list:
    """Enquanto houver operação aberta, disparo novo é DESCARTADO.

    DEFEITO QUE ISSO CORRIGE (medido 27/11, 26/11)
        `trava_espacial` bloqueia por PREÇO e TEMPO (±35 pts / 180 s), não por
        posição. Dois eventos em preços diferentes disparavam juntos.

        Medido nos 255 eventos exportados: 173 sobreposições, com até
        7 POSIÇÕES ABERTAS SIMULTANEAMENTE.

        Isso não é só um defeito de desenho. Toda a medição da v2/v3 tratou os
        eventos como operações independentes — o alpha de +3,01 por trade somava
        risco que uma conta real jamais teria. Com 7 simultâneas, o número por
        operação não é o número por conta.

    REGRA
        Um trade aberto bloqueia QUALQUER disparo novo, em qualquer preço,
        até ele fechar (alvo, stop ou horizonte). É a regra de uma conta de
        tamanho fixo com uma posição — a mesma que o A9 usa.

        Ordem de avaliação preservada: o evento mais antigo tem prioridade.
        Um evento descartado NÃO consome cooldown de preço.
    """
    saida = []
    livre_em = None
    ts = precos.index
    mid = precos["mid"].to_numpy()
    for e in ev:
        if livre_em is not None and e["ts"] < livre_em:
            continue                      # posição aberta: descarta
        i = int(e["i"])
        lado = int(e["lado"])
        i_fim = min(int(ts.searchsorted(e["ts"] + timedelta(seconds=horizonte_s))),
                    len(mid))
        if i_fim <= i:
            continue
        mov = (mid[i:i_fim] - mid[i]) * lado
        ia = np.flatnonzero(mov >= alvo)
        is_ = np.flatnonzero(mov <= -stop)
        if len(ia) and (not len(is_) or ia[0] < is_[0]):
            k = int(ia[0])                # alvo
        elif len(is_):
            k = int(is_[0])               # stop
        else:
            k = len(mov) - 1              # horizonte
        saida.append(e)
        livre_em = ts[i + k]
    return saida


# ═══════════════════════════════ 4. AVALIAÇÃO
def mede(precos: pd.DataFrame, i0: int, direcao: int, poc, vwap,
         alvo=ALVO_PTS, stop=STOP_TECNICO) -> float | None:
    """Percorre o mid até alvo, stop ou horizonte. Em pontos.

    VETORIZADO: a versão com laço em Python custava 250 eventos × 20 controles
    × 240 s = 1,2 M iterações por dia e não terminava. Aqui o recorte da
    janela sai em duas buscas (`searchsorted`) e o `argmax` acha a primeira
    barreira tocada em O(n) vetorizado.
    """
    if i0 >= len(precos):
        return None
    ts = precos.index
    t0 = ts[i0]
    p0 = precos["mid"].iloc[i0]
    fim = t0 + timedelta(seconds=HORIZONTE_S)
    i_fim = ts.searchsorted(fim, side="right")
    if i_fim <= i0:
        return 0.0
    mov = (precos["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    bateu_alvo = np.flatnonzero(mov >= alvo)
    bateu_stop = np.flatnonzero(mov <= -stop)
    ia = bateu_alvo[0] if len(bateu_alvo) else None
    is_ = bateu_stop[0] if len(bateu_stop) else None
    if ia is not None and (is_ is None or ia < is_):
        return float(alvo)
    if is_ is not None:
        return float(-stop)
    return float(mov[-1])


def controle(precos: pd.DataFrame, indice_ts, direcao, poc, vwap, rng, n):
    """Controles pareados por HORÁRIO: mesmo minuto, ±2 min de jitter."""
    vals = []
    idx = list(precos.index)
    for ts0 in indice_ts:
        alvo_t = ts0
        for _ in range(n):
            jit = rng.randint(-120, 120)
            t = alvo_t + timedelta(seconds=jit)
            i = precos.index.searchsorted(t)
            if i >= len(precos):
                continue
            r = mede(precos, i, direcao, poc, vwap)
            if r is not None:
                vals.append(r)
    return vals


def main() -> int:
    # `global` tem de vir ANTES de qualquer uso: os `default=` abaixo leem as
    # constantes de módulo, e declarar global depois disso é SyntaxError.
    global ALVO_PTS, STOP_TECNICO, HORIZONTE_S
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="2026-11-23,2026-11-24,2026-11-25,2026-11-26")
    ap.add_argument("--hora-ini", default="09:00")
    ap.add_argument("--hora-fim", default="16:10")
    ap.add_argument("--json", default="")
    ap.add_argument("--alvo", type=float, default=ALVO_PTS,
                    help=f"barreira de alvo em pts (padrão {ALVO_PTS})")
    ap.add_argument("--stop", type=float, default=STOP_TECNICO,
                    help=f"barreira de stop em pts (padrão {STOP_TECNICO})")
    ap.add_argument("--horizonte", type=int, default=HORIZONTE_S,
                    help=f"horizonte máximo em segundos (padrão {HORIZONTE_S})")
    a = ap.parse_args()
    ALVO_PTS, STOP_TECNICO, HORIZONTE_S = a.alvo, a.stop, a.horizonte
    dias = [d.strip() for d in a.dias.split(",") if d.strip()]

    import random
    rng = random.Random(SEMENTE)

    print("=" * 78)
    print("MOTOR v2 — SENSORES NORMALIZADOS + 3 MÁQUINAS DE ESTADO")
    print(f"barreira: alvo +{ALVO_PTS:.0f} / stop técnico −{STOP_TECNICO:.0f} "
          f"/ horizonte {HORIZONTE_S}s / custo {CUSTO}")
    print(f"cooldown: ±{COOLDOWN_FAIXA:.0f} pts por {COOLDOWN_S:.0f}s "
          f"(afrouxa em >{COOLDOWN_AFROUXA:.0f})")
    print("=" * 78)

    cur = conecta().cursor()
    todos = []
    for dia in dias:
        tk = carrega_ticks(cur, dia)
        bk = carrega_book(cur, dia)
        if tk.empty or bk.empty:
            print(f"\n{dia}: sem dados")
            continue
        n0t, n0b = len(tk), len(bk)
        tk = recorta_buraco(tk, dia)
        bk = recorta_buraco(bk, dia)
        corte_t, corte_b = n0t - len(tk), n0b - len(bk)

        h_ini = pd.Timestamp(f"{dia} {a.hora_ini}", tz=BRT)
        h_fim = pd.Timestamp(f"{dia} {a.hora_fim}", tz=BRT)
        tk = tk[(tk["ts"] >= h_ini) & (tk["ts"] < h_fim)]
        bk = bk[(bk["ts"] >= h_ini) & (bk["ts"] < h_fim)]
        if tk.empty or bk.empty:
            print(f"\n{dia}: vazio no recorte")
            continue

        piv = pivot_book(bk)
        s = monta_sensores(tk, piv)

        # ── SEM LOOK-AHEAD (auditoria 01/12/2026) ────────────────────────
        #   Antes: `estruturas(tk)` e `np.percentile(imp, …)` eram calculados
        #   sobre o DIA INTEIRO e usados como gate de cada segundo. O gatilho
        #   de 10h era condicionado a uma Value Area que só existe às 17h —
        #   o detector enxergava o futuro, e o alpha medido não é o alpha de
        #   uma conta real.
        #
        #   Agora tudo é PROGRESSIVO: em cada segundo só se usa o que já
        #   tinha acontecido. São três séries causais, alinhadas em `s`:
        #
        #     poc_t/vah_t/val_t  — Value Area até aquele segundo
        #     lim_baixo_t/alto_t — percentil de impacto até aquele segundo
        #
        #   `estruturas()` continua existindo para o cabeçalho do relatório
        #   (valor de FIM de dia é descritivo, não gate) — mas nunca entra em
        #   decisão.
        poc, vah, val = estruturas(tk)              # descritivo: fim do dia
        vwap_fim = (float(s["vwap"].dropna().iloc[-1])
                    if s["vwap"].notna().any() else poc)
        poc_t, vah_t, val_t = estruturas_progressivas(tk)
        s["poc_t"], s["vah_t"], s["val_t"] = poc_t, vah_t, val_t
        s["lim_baixo_t"] = percentil_progressivo(s["impacto_preco"],
                                                 IMPACTO_BAIXO_PCT)
        s["lim_alto_t"] = percentil_progressivo(s["impacto_preco"],
                                               IMPACTO_ALTO_PCT)

        imp = s["impacto_preco"].replace([np.inf, -np.inf], np.nan).dropna()
        imp = imp[imp > 0]
        lim_baixo = float(np.percentile(imp, IMPACTO_BAIXO_PCT)) if len(imp) else 0.0
        lim_alto = float(np.percentile(imp, IMPACTO_ALTO_PCT)) if len(imp) else 0.0

        print(f"\n{dia}: {len(tk):,} ticks | {len(piv):,} segundos de book "
              f"| buraco: −{corte_t:,} ticks")
        print(f"  POC {poc:,.0f} · VAH {vah:,.0f} · VAL {val:,.0f} · "
              f"VWAP {vwap_fim:,.0f}")
        print(f"  impacto_preco: baixo≤{lim_baixo:.2f} alto≥{lim_alto:.2f}")

        # ESTA É A LINHA QUE MUDA O RESULTADO: os gatilhos recebem as séries
        # causais, não os escalares do fim do dia. (auditoria 01/12/2026)
        ev = []
        ev += gatilho_absorcao(s, s["poc_t"], s["vah_t"], s["val_t"],
                               s["lim_baixo_t"])
        ev += gatilho_sweep(s, s["poc_t"], s["vah_t"], s["val_t"],
                            s["lim_alto_t"])
        ev += gatilho_exaustao(s)
        for e in ev:
            e["dia"] = dia
        antes = len(ev)
        ev = trava_espacial(sorted(ev, key=lambda x: x["ts"]))
        print(f"  gatilhos: {antes} brutos → {len(ev)} após trava espacial")

        if not ev:
            continue

        # mede eventos e controles
        # `aleat`: 20 instantes sorteados no dia, mesma direção do evento.
        # É o controle de DRIFT — separa "o gatilho acertou" de "o dia andou".
        idx_validos = list(range(len(s)))
        linhas = []
        for e in ev:
            r = mede(s, e["i"], e["lado"], poc, vwap_fim)
            if r is None:
                continue
            ctr = controle(s, [e["ts"]], e["lado"], poc, vwap_fim, rng, N_CONTROLE)
            aleat = []
            for _ in range(20):
                i_r = rng.choice(idx_validos)
                v = mede(s, i_r, e["lado"], poc, vwap_fim)
                if v is not None:
                    aleat.append(v)
            linhas.append({**e, "ret": r,
                           "ctrl": float(np.mean(ctr)) if ctr else np.nan,
                           "ctrl_aleat": float(np.mean(aleat)) if aleat else np.nan})
        todos += linhas
        print(f"  medidos: {len(linhas)}")

    if not todos:
        print("\nnenhum evento medido")
        return 1

    df = pd.DataFrame(todos)
    print("\n" + "=" * 78)
    print("TABELA COMPARATIVA POR GATILHO (4 dias, custo 7,5 pts)")
    print("=" * 78)
    print(f"{'gatilho':<12}{'n':>5}{'acerto':>8}{'bruto':>9}{'líquido':>9}"
          f"{'ctrl bruto':>12}{'ALPHA':>9}{'t':>7}")
    print("-" * 78)
    resumo = {}
    for g in ("absorcao", "sweep", "exaustao"):
        sub = df[df["gatilho"] == g]
        if sub.empty:
            print(f"{g:<12}{0:>5}  sem eventos")
            continue
        r = sub["ret"].to_numpy()
        c = sub["ctrl"].to_numpy()
        ok = np.isfinite(c)
        alpha = (r[ok] - c[ok])
        t = float(alpha.mean() / (alpha.std(ddof=1) / np.sqrt(len(alpha)))) \
            if len(alpha) > 2 and alpha.std(ddof=1) > 0 else np.nan
        print(f"{g:<12}{len(sub):>5}{(r > 0).mean()*100:>7.1f}%"
              f"{r.mean():>+9.2f}{r.mean()-CUSTO:>+9.2f}"
              f"{c[ok].mean():>+12.2f}{alpha.mean():>+9.2f}{t:>+7.2f}")
        resumo[g] = {"n": len(sub), "bruto": float(r.mean()),
                     "liq": float(r.mean() - CUSTO),
                     "ctrl": float(c[ok].mean()),
                     "alpha": float(alpha.mean()), "t": t}

    print("-" * 78)
    print("ALPHA = bruto do gatilho − bruto do controle pareado por horário.")
    print("Se ALPHA ≈ 0, o gatilho não acrescenta nada ao horário.")

    # ── RECORTE POR DIA ──────────────────────────────────────────────────
    # O teste que separa GATILHO de SORTE DE CALENDÁRIO. Com 4 dias, uma média
    # agregada pode ser um dia só puxando. Aqui cada dia aparece sozinho: se
    # o alpha de um gatilho vier de 1 dia em 4, não é gatilho.
    print("\n" + "=" * 78)
    print("RECORTE POR DIA — o alpha sobrevive em cada dia separado?")
    print("=" * 78)
    print(f"{'gatilho':<11}{'dia':<12}{'lado':<7}{'n':>4}{'bruto':>9}"
          f"{'ctrl':>8}{'ALPHA':>9}")
    print("-" * 78)
    for g in ("absorcao", "sweep", "exaustao"):
        for dia in sorted(df[df["gatilho"] == g]["dia"].unique()):
            dd = df[(df["gatilho"] == g) & (df["dia"] == dia)]
            for lado, nome_lado in ((1, "LONG"), (-1, "SHORT")):
                sl = dd[dd["lado"] == lado]
                c = sl["ctrl"].dropna()
                if len(sl) < 8 or not len(c):
                    continue
                r = sl["ret"].to_numpy()
                print(f"{g:<11}{dia[-5:]:<12}{nome_lado:<7}{len(sl):>4}"
                      f"{r.mean():>+9.2f}{c.mean():>+8.2f}"
                      f"{r.mean()-c.mean():>+9.2f}")
        print("-" * 78)

    # ── CONTROLE DE DRIFT: o dia ter subido explica o resultado? ──────────
    # O controle por horário não separa "o gatilho acertou" de "o dia subiu e
    # qualquer compra acertaria". Foi esse teste que derrubou o ±50/180 da v1:
    # comprar em 2.000 instantes aleatórios do dia 26 dava acerto 64,6%,
    # idêntico ao da absorção.
    # Aqui: para cada evento, sorteia instantes do MESMO dia, nas mesmas
    # proporções de lado (LONG/SHORT) do gatilho.
    print("\n" + "=" * 78)
    print("CONTROLE DE DRIFT — mesma direção, instantes aleatórios do mesmo dia")
    print("=" * 78)
    print(f"{'gatilho':<12}{'lado':<8}{'n':>5}{'acerto':>8}{'bruto':>9}"
          f"{'aleatór':>10}{'ALPHA drift':>13}")
    print("-" * 78)
    for g in ("absorcao", "sweep", "exaustao"):
        sub = df[df["gatilho"] == g]
        if sub.empty:
            continue
        for lado, nome_lado in ((1, "LONG"), (-1, "SHORT")):
            sl = sub[sub["lado"] == lado]
            if len(sl) < 5:
                continue
            aleat = sl["ctrl_aleat"].dropna().to_numpy()
            if not len(aleat):
                continue
            r = sl["ret"].to_numpy()
            print(f"{g:<12}{nome_lado:<8}{len(sl):>5}"
                  f"{(r > 0).mean()*100:>7.1f}%{r.mean():>+9.2f}"
                  f"{aleat.mean():>+10.2f}{r.mean()-aleat.mean():>+13.2f}")
    if a.json:
        import json
        json.dump(resumo, open(a.json, "w"), indent=1)
        print(f"\nsalvo em {a.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
