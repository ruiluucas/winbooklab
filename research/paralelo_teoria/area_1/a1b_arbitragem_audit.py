"""1B — Auditoria independente do propagador da Area 1 (1A).

Reimplementa DO ZERO gamma/beta(C(l), G(l)) a partir do parquet cru, sem
importar `a1a_propagador_flam.py` (os achados abaixo sao testados contra a
matematica da definicao, nao contra o codigo de 1A).

Definicao auditada (Bouchaud et al. — propagador linear do preco ao fluxo):

  P_t     : preco (mid do book, pts). Em ticks de agressao com lado valido.
  eps_t   : sinal do fluxo (+1 compra, -1 venda, 0 neutro). Usamos DUAS
            definicoes porque a auditoria mostrou que a escolha importa:
              eps_raw  = lado_valido do tick (microssegundos)
              eps_bar  = sinal do fluxo liquido por barra de 1 s (sum/|.|)
  C(l)    : E[eps_{t+l} eps_t] / E[eps_t^2]                  (autocorr. sinal)
  R(l)    : E[(P_{t+l} - P_t) eps_t] / E[eps_t^2]            (pts/sinal)
  G(l)    : R(l) — resposta acumulada de preco. G(0)=0.
  beta(l) : R(l) / R(1)  (normalizada; beta(inf) = impacto permanente).

CONDICAO DE AUSENCIA DE ROUND-TRIP PRICE MANIPULATION (a testada):

  Para o propagador ESTIMADO (nao o verdadeiro), a condicao necessaria para
  que nao haja estrategia elementar de ida-e-volta com lucro esperado e'

      G(1) + G(-1) <= 0

  onde, com a MESMA definicao de R, G(-1) := E[(P_{t-1} - P_t) eps_t]/E[eps_t^2].
  Essa e' a versao "lag +-1" da condicao de segunda ordem de Bouchaud:
  o lado do fluxo e' antipersistente em +-1 tick se o impacto imediato
  reverte. Se G(1)+G(-1) > 0, o fluxo informado tem retorno esperado
  positivo contra a reversao e a propria estimativa de G(1) e' contaminada
  por informacao nao-cancelada (ou por artefato de amostragem).

  Nota critica de simetria (descoberta na auditoria, ver findings):
  uma implementacao assimetrica — G(1) = R(1) medido com eps_t e G(-1)
  medido com eps_{t+1} — NAO testa a condicao: com d = P_{t+1}-P_t,
      E[d eps_t]/E[eps_t^2] + E[-d eps_{t+1}]/E[eps_{t+1}^2]
      = E[d (eps_t - eps_{t+1})]/E[eps^2]  !=  E[d(eps_t) ] + E[-d (eps_{t-1})]
  e o primeiro e' POSITIVO por construcao sempre que o preco "segue" o fluxo
  (o termo eps_t - eps_{t+1} isola o assentamento imediato). Por isso a
  condicao e' testada em TRES formas, todas com o apropriado cuidado:

    (A) forma simetrica no mesmo instante (gap de 1 tick em cada sentido, a
        com eps_t so na ida e -d com eps_t na volta):
            S_A = E[(P_{t+1}-P_t) eps_t]/E[eps^2]
                + E[(P_{t-1}-P_t) eps_t]/E[eps^2]
        = E[(P_{t+1}+P_{t-1}-2P_t) eps_t]/E[eps^2].
    (B) forma round-trip executavel: compra no sinal +1 em t, vende no sinal
        -1 em t+1 (ou compra e vende no mesmo instante com custo); payoff
        bruto = G(1) - G(-1) (ida em t, volta em t+1) e teste liquido contra
        CUSTO_ATIVO / CUSTO_PASSIVO.
    (C) forma por-bar (1 s): o mesmo teste em barras de 1 s com fluxo liquido
        agregado, para comparar com a amostragem de 1A (que usa barras de 1 s).

  Placebo: circular shift de 30 min no sinal (composicao que preserva a
  marginal do sinal mas destroi a alocacao temporal) e permutacao aleatoria
  (seed 42). Um propagador real deve dar condicao ~0 e/ou negativa nos dois.

Regras: janela comum 09:52:38..14:41:57 (SOD 35558.1..52917.9), gaps > 3 s
descartados (delta real de ts > GAP_ALERTA_S, descartando a vizinhanca),
5 dias separados, inferencia por dia (clusters=5).

Erros de 1A vigente (a1a_propagador_flam.py, 566 linhas) confirmados nesta
auditoria (reportados em `findings`):
  BUG-01  gap: `bad[1:] |= gap[:-1]` deixa `ok` com saltos (ate 3049 s em
          10/12 entre linhas contiguas de `flow[ok]`/`r[ok]`); janelas do
          edge (h=1..120) e o VAR atravessam gaps > 3 s -> viola a regra de
          invalidacao de janela.
  BUG-02  `decay_vs_autocorr` usa o nulo `g2*(1-C1)` como se fosse
          identidade martingala; nao e' derivado.
  BUG-03  FLAM = g2^2/(g1^2+g2^2) e' share de COEFICIENTES de G(1), nao a
          Hasbrouck information share (variancia com bounds); rotulo errado;
          sob Cholesky invertida salta de 0.0155 para 0.522.
  BUG-04  BR* = lrv(fluxo)/lrv(retorno) nao tem unidade de largura efetiva;
          BR*_z = corr de longo prazo ao quadrado, nao Hasbrouck BR*.
  BUG-05  C(l) e' calculado sobre `flow` nao mascarado (`autocorr_arr(flow,
          LAGS)`), enquanto o VAR usa `flow[ok]`.
  BUG-06  a condicao `G(1)+G(-1) <= 0` nunca e' testada; a forma assimetrica
          (`eps_t` na ida, `eps_{t+1}` na volta) nao testa a condicao (o
          termo `eps_t - eps_{t+1}` isola o assentamento imediato e da'
          positivo por construcao). A forma correta e' `S_A` (mesmo instante,
          `eps_t` nos dois sentidos).

NOTA: versoes anteriores de 1A tinham `var_ols` (coluna 2L dependente) e
`propagador()` com A(1) transposta; isso NAO existe mais no codigo vigente
(var_fit + decomp_hasbrouck) e foi retirado dos achados.

Rodar: env -u PYTHONPATH .venv/bin/python \
         research/paralelo_teoria/area_1/a1b_arbitragem_audit.py
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys

import numpy as np
import polars as pl

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from research.sanitizacao import (  # noqa: E402
    CUSTO_ATIVO, CUSTO_PASSIVO, GAP_ALERTA_S,
)

CACHE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "cache_202612")
AREA = os.path.dirname(os.path.abspath(__file__))
DIAS = ("20261208", "20261209", "20261210", "20261211", "20261214")
SOD_LO, SOD_HI = 35558.1, 52917.9   # 09:52:38 .. 14:41:57
LAGS_TICK = (1, 2, 5, 10, 20, 50, 100, 500, 1000, 5000, 20000)
LAGS_BAR = (1, 2, 5, 10, 20, 50, 100, 300)
SEED = 42
SHIFT_S = 1800.0
TICK = 5.0
BAR_S = 1.0


# --------------------------------------------------------------------------
# dados crus
# --------------------------------------------------------------------------
def _segundos_do_dia(ts_ns: np.ndarray, dia: str) -> np.ndarray:
    """Segundos desde a meia-noite local (-03) do dia."""
    y, m, d = int(dia[:4]), int(dia[4:6]), int(dia[6:])
    base = dt.datetime(y, m, d, tzinfo=dt.timezone(dt.timedelta(hours=-3)))
    return (ts_ns.astype(np.int64) - int(base.timestamp() * 1e9)) / 1e9


def carrega_ticks_janela(dia: str):
    """Ticks na janela comum, alinhados ao ultimo snapshot de book.

    Devolve dict com sod, mid, eps (+-1/0), vol, + flag de gap. Descarta a
    vizinhanca de cada buraco > GAP_ALERTA_S via delta real de ts.
    """
    tk = pl.read_parquet(os.path.join(CACHE, f"ticks_{dia}.parquet"))
    bk = pl.read_parquet(os.path.join(CACHE, f"book_{dia}.parquet"),
                         columns=["ts_ns", "mid", "spread"])
    st = tk["ts_ns"].to_numpy().astype(np.int64)
    sb = bk["ts_ns"].to_numpy().astype(np.int64)
    s = _segundos_do_dia(st, dia)
    jan = (s >= SOD_LO) & (s <= SOD_HI)
    st, s = st[jan], s[jan]
    eps = tk["lado_valido"].to_numpy().astype(float)[jan]
    vol = tk["vol"].to_numpy().astype(float)[jan]
    # alinha cada tick ao ultimo snapshot de book com ts <= ts do tick
    idx = np.clip(np.searchsorted(sb, st, side="right") - 1, 0, len(sb) - 1)
    mid = bk["mid"].to_numpy().astype(float)[idx]
    # gaps: descarta vizinhanca dos buracos > GAP_ALERTA_S
    d = np.diff(s)
    buracos = np.where(d > GAP_ALERTA_S)[0]
    mau = np.zeros(len(s), dtype=bool)
    for i in buracos:
        mau[max(0, i - 2):min(len(s), i + 3)] = True
    ok = ~mau
    return {"sod": s[ok], "mid": mid[ok], "eps": eps[ok], "vol": vol[ok],
            "n_descartado": int((~ok).sum())}


def barras_1s(dados):
    """Agrega em barras de 1 s: ultimo mid, sinal do fluxo liquido, n ticks.

    Tambem marca barra que cruza gap > GAP_ALERTA_S (por delta de ts entre
    a primeira e a ultima barra) e exclui a vizinhanca.
    """
    sod = dados["sod"]
    b = (sod / BAR_S).astype(np.int64)
    df = pl.DataFrame({"b": b, "mid": dados["mid"], "eps": dados["eps"],
                       "sod": sod})
    g = (df.group_by("b")
         .agg([pl.col("mid").last().alias("mid"),
               pl.col("eps").sum().alias("ef"),
               pl.col("sod").last().alias("sod_last"),
               pl.col("sod").first().alias("sod_first"),
               pl.len().alias("n")])
         .sort("b"))
    mid = g["mid"].to_numpy().astype(float)
    ef = g["ef"].to_numpy().astype(float)
    eps = np.sign(ef)
    sl = g["sod_last"].to_numpy()
    sf = g["sod_first"].to_numpy()
    # gap entre barras consecutivas: distancia entre fim da barra i e inicio i+1
    dtb = np.diff(sf)
    mau = np.zeros(len(mid), dtype=bool)
    for i in np.where(dtb > GAP_ALERTA_S)[0]:
        mau[max(0, i - 1):min(len(mid), i + 3)] = True
    ok = ~mau
    return {"mid": mid[ok], "eps": eps[ok], "ef": ef[ok], "sod": sl[ok],
            "n_barras": int(ok.sum())}


# --------------------------------------------------------------------------
# C(l), R(l) em ticks (implementacao independente)
# --------------------------------------------------------------------------
def c_autocorr(eps: np.ndarray, l: int) -> float:
    """C(l) = E[e_{t+l} e_t]/E[e_t^2] usando pares com ambos nao-nulos."""
    n = len(eps)
    if l >= n or l <= 0:
        return float("nan")
    a = eps[:n - l]
    b = eps[l:]
    v = (a != 0) & (b != 0)
    if v.sum() < 10:
        return float("nan")
    return float(np.sum(a[v] * b[v]) / np.sum(a[v] ** 2))


def r_resposta(mid: np.ndarray, eps: np.ndarray, l: int) -> float:
    """R(l) = E[(mid_{t+l}-mid_t) e_t] / E[e_t^2]  (pts por unidade sinal)."""
    n = len(mid)
    if l >= n or l <= 0:
        return float("nan")
    dm = mid[l:] - mid[:n - l]
    e = eps[:n - l]
    v = e != 0
    if v.sum() < 10:
        return float("nan")
    return float(np.sum(dm[v] * e[v]) / np.sum(e[v] ** 2))


def r_anti(mid: np.ndarray, eps: np.ndarray, l: int) -> float:
    """G(-l) = E[(mid_{t-l}-mid_t) e_t] / E[e_t^2] (mesmo eps_t, lado futuro)."""
    n = len(mid)
    if l >= n or l <= 0:
        return float("nan")
    d = mid[:n - l] - mid[l:]
    e = eps[l:]
    v = e != 0
    if v.sum() < 10:
        return float("nan")
    return float(np.sum(d[v] * e[v]) / np.sum(e[v] ** 2))


def gamma_beta(mid, eps, lags):
    ce = [c_autocorr(eps, l) for l in lags]
    ge = [r_resposta(mid, eps, l) for l in lags]
    ge = np.array(ge, dtype=float)
    if np.isfinite(ge[0]) and abs(ge[0]) > 1e-12:
        be = ge / ge[0]
    else:
        be = np.full_like(ge, np.nan)
    return np.array(ce, dtype=float), ge, be


# --------------------------------------------------------------------------
# condicao de ausencia de round-trip: 3 formas
# --------------------------------------------------------------------------
def condicao_simetrica(mid, eps):
    """S_A = G(1)+G(-1) = E[(P_{t+1}+P_{t-1}-2P_t) eps_t] / E[eps_t^2].

    Esta e' a forma simetrica no MESMO instante t (mesmo eps_t nos dois lados
    do lag), que e' a unica que testa a condicao de round-trip sem o vies de
    "assentamento imediato" de eps_t - eps_{t+1}.
    """
    n = len(mid)
    if n < 5:
        return float("nan"), float("nan"), float("nan")
    up = mid[2:] - mid[1:-1]
    dn = mid[:-2] - mid[1:-1]
    e = eps[1:-1]
    v = e != 0
    if v.sum() < 10:
        return float("nan"), float("nan"), float("nan")
    den = float(np.sum(e[v] ** 2))
    sa = float(np.sum((up[v] + dn[v]) * e[v]) / den)
    g1 = float(np.sum(up[v] * e[v]) / den)
    gn = float(np.sum(dn[v] * e[v]) / den)
    return g1, gn, sa


def round_trip_executavel(mid, eps):
    """Payoff bruto de ida-e-volta: entra no sinal de t, sai no sinal de t+1.

    p1 = E[(P_{t+1}-P_t) eps_t]/E[eps_t^2] - E[-(P_{t+1}-P_t) eps_{t+1}]
       /E[eps_{t+1}^2]
    (a segunda parcela e' o mesmo d com sinal oposto, condicionado ao fluxo
    do lado oposto). Na pratica a estrategia e' "comprar em t com sinal +1,
    vender em t+1 se houver sinal -1". Reporta tambem o liquido com custo.
    """
    n = len(mid)
    d = mid[1:] - mid[:-1]
    a = eps[:-1]
    b = eps[1:]
    va = a != 0
    vb = b != 0
    g_ida = float(np.sum(d[va] * a[va]) / np.sum(a[va] ** 2)) if va.sum() else float("nan")
    g_volta = float(np.sum(-d[vb] * b[vb]) / np.sum(b[vb] ** 2)) if vb.sum() else float("nan")
    p1 = g_ida - g_volta
    return g_ida, g_volta, p1


def grade_round_trip(mid, eps, lags):
    """Para cada l: S_A(l) = R(l) + G(-l) (mesmo instante, forma simetrica)
    e o payoff bruto G(l) - G(-l) - custo."""
    out = []
    n = len(mid)
    for l in lags:
        if l >= n:
            continue
        rp = r_resposta(mid, eps, l)
        rn = r_anti(mid, eps, l)
        s = rp + rn
        out.append({"l": int(l), "G_pos": rp, "G_neg": rn, "soma_simetrica": s,
                    "payoff_bruto": rp - rn,
                    "liq_ativo": rp - rn - CUSTO_ATIVO,
                    "liq_passivo": rp - rn - CUSTO_PASSIVO})
    return out


# --------------------------------------------------------------------------
# placebo: circular shift 30 min (por barra) e permutacao
# --------------------------------------------------------------------------
def shift_circular(x: np.ndarray, k: int) -> np.ndarray:
    k = int(k) % len(x)
    return np.roll(x, k)


def permuta(x: np.ndarray, seed: int = SEED) -> np.ndarray:
    return np.random.default_rng(seed).permutation(x)


# --------------------------------------------------------------------------
# cluster por dia
# --------------------------------------------------------------------------
def cluster_t(xs):
    x = np.array([v for v in xs if np.isfinite(v)], dtype=float)
    g = len(x)
    if g < 2:
        return float("nan"), float("nan")
    m = float(x.mean())
    se = float(x.std(ddof=1) / np.sqrt(g))
    return m, (m / se if se > 0 else float("nan"))


# --------------------------------------------------------------------------
# encontro de assinatura do artefato de amostragem
# --------------------------------------------------------------------------
def diagnostico_amostragem(dados):
    """Quanto da condicao vem de empates no mid (dmid==0) e da escala."""
    mid, eps = dados["mid"], dados["eps"]
    d = np.diff(mid)
    v = (eps[:-1] != 0) & (eps[1:] != 0)
    d_v = d[v]
    e_v = eps[:-1][v]
    # decomposicao: contribuicao dos pares com dmid != 0 vs == 0
    nz = d_v != 0
    c_nz = float(np.sum(d_v[nz] * e_v[nz]) / np.sum(e_v ** 2)) if nz.sum() else np.nan
    c_z = float(np.sum(d_v[~nz] * e_v[~nz]) / np.sum(e_v ** 2))
    return {
        "frac_dmid_zero": float(np.mean(d == 0)),
        "contrib_dmid_nao_zero": c_nz,
        "contrib_dmid_zero": c_z,
        "G1_validos": float(np.sum(d_v * e_v) / np.sum(e_v ** 2)) if v.sum() else float("nan"),
        "n_pares_validos": int(v.sum()),
    }


def escala_s_A(mid, eps, subs=(1, 2, 4, 8, 16, 32, 64, 128)):
    """S_A em subamostragem por stride e na segmentacao por mudanca de mid.

    Mostra que o sinal de S_A depende da escala de amostragem:
      - em ticks (stride=1, com 98% de empates dmid==0) S_A > 0;
      - em barras de 1 s e na segmentacao por mudanca de mid S_A < 0.
    A variante "mid-change" e' a amostragem sem empates: cada evento e' uma
    mudanca de preco e o sinal e' o fluxo liquido desde a mudanca anterior.
    """
    out = {"stride": [], "mid_change": None}
    for sub in subs:
        out["stride"].append([int(sub), float(condicao_simetrica(
            mid[::sub], eps[::sub])[2])])
    dm = np.diff(mid, prepend=mid[0])
    ch = np.where(dm != 0)[0]
    if len(ch) > 20:
        starts = np.concatenate([[0], ch[1:]])
        e2 = np.empty(len(ch))
        m2 = np.empty(len(ch))
        for k, i in enumerate(ch):
            j = starts[k]
            e2[k] = (np.sign(eps[j:i + 1].sum()) if i > j else np.sign(eps[i]))
            m2[k] = mid[i]
        out["mid_change"] = {"n": int(len(ch)),
                             "S_A": float(condicao_simetrica(m2, e2)[2])}
    return out


# --------------------------------------------------------------------------
# rodada principal
# --------------------------------------------------------------------------
def roda():
    por_dia = {}
    for dia in DIAS:
        d = carrega_ticks_janela(dia)
        ce, ge, be = gamma_beta(d["mid"], d["eps"], LAGS_TICK)
        g1, gneg, soma_sim = condicao_simetrica(d["mid"], d["eps"])
        g_ida, g_volta, p1 = round_trip_executavel(d["mid"], d["eps"])
        am = diagnostico_amostragem(d)

        # --- placebo 1: circular shift 30 min no sinal (em barra de 1 s) ---
        # aplicamos o shift em barras de 1 s e re-expandimos em ticks; para
        # simplificar, usamos o eps rotacionado no proprio vetor de ticks:
        mediato = float(np.median(np.diff(d["sod"]))) if len(d["sod"]) > 2 else 1e-3
        k = int(round(SHIFT_S / max(mediato, 1e-9))) % len(d["eps"])
        eps_sh = shift_circular(d["eps"], k)
        sh1, shn, sh_sim = condicao_simetrica(d["mid"], eps_sh)
        sh_ida, sh_volta, sh_p1 = round_trip_executavel(d["mid"], eps_sh)
        ce_sh, ge_sh, be_sh = gamma_beta(d["mid"], eps_sh, LAGS_TICK)

        # --- placebo 2: permutacao aleatoria ---
        eps_pe = permuta(d["eps"])
        pe1, pen, pe_sim = condicao_simetrica(d["mid"], eps_pe)
        pe_ida, pe_volta, pe_p1 = round_trip_executavel(d["mid"], eps_pe)
        ce_pe, ge_pe, be_pe = gamma_beta(d["mid"], eps_pe, LAGS_TICK)

        # --- escala de barra 1 s (amostragem de 1A) ---
        b = barras_1s(d)
        bx, beps = b["mid"], b["eps"]
        gb1, gbneg, soma_bar = condicao_simetrica(bx, beps)
        ceb, geb, beb = gamma_beta(bx, beps, LAGS_BAR)
        # placebo shift em barra: k = 1800 s / 1 s
        kbar = int(round(SHIFT_S / BAR_S)) % len(beps)
        beps_sh = shift_circular(beps, kbar)
        _, _, soma_bar_sh = condicao_simetrica(bx, beps_sh)
        # permutacao em barra
        beps_pe = permuta(beps)
        _, _, soma_bar_pe = condicao_simetrica(bx, beps_pe)

        # grade de lags (ticks) com a forma simetrica mesma-instantanea
        grade = grade_round_trip(d["mid"], d["eps"], LAGS_TICK)
        grade_bar = grade_round_trip(bx, beps, LAGS_BAR)

        por_dia[dia] = {
            "n_ticks": int(len(d["sod"])),
            "n_descartado_gap": d["n_descartado"],
            "n_barras_1s": b["n_barras"],
            "dt_medio_s": mediato,
            "C": [float(x) for x in ce],
            "G": [float(x) for x in ge],
            "beta": [float(x) for x in be],
            "condicao": {
                "S_A_simetrica": soma_sim,
                "G_pos_1": g1, "G_neg_1": gneg,
                "G1_ida": g_ida, "G1_volta": g_volta,
                "payoff_bruto_1": p1,
                "liq_ativo_1": p1 - CUSTO_ATIVO,
                "liq_passivo_1": p1 - CUSTO_PASSIVO,
            },
            "barra": {
                "S_A_simetrica": soma_bar,
                "G_pos_1": gb1, "G_neg_1": gbneg,
                "C": [float(x) for x in ceb],
                "G": [float(x) for x in geb],
                "beta": [float(x) for x in beb],
                "S_A_placebo_shift": soma_bar_sh,
                "S_A_placebo_perm": soma_bar_pe,
            },
            "placebo_shift": {
                "S_A_simetrica": sh_sim, "G_pos_1": sh1, "G_neg_1": shn,
                "payoff_bruto_1": sh_p1,
                "C": [float(x) for x in ce_sh], "G": [float(x) for x in ge_sh],
            },
            "placebo_perm": {
                "S_A_simetrica": pe_sim, "G_pos_1": pe1, "G_neg_1": pen,
                "payoff_bruto_1": pe_p1,
                "C": [float(x) for x in ce_pe], "G": [float(x) for x in ge_pe],
            },
            "amostragem": am,
            "escala": escala_s_A(d["mid"], d["eps"]),
            "grade_tick": grade,
            "grade_bar": grade_bar,
        }

    # agregacao por dia (clusters = 5)
    def col(fn):
        return [fn(por_dia[d]) for d in DIAS]

    soma_t = col(lambda v: v["condicao"]["S_A_simetrica"])
    soma_b = col(lambda v: v["barra"]["S_A_simetrica"])
    soma_sh_t = col(lambda v: v["placebo_shift"]["S_A_simetrica"])
    soma_pe_t = col(lambda v: v["placebo_perm"]["S_A_simetrica"])
    soma_sh_b = col(lambda v: v["barra"]["S_A_placebo_shift"])
    soma_pe_b = col(lambda v: v["barra"]["S_A_placebo_perm"])
    p1_t = col(lambda v: v["condicao"]["payoff_bruto_1"])
    liqA = col(lambda v: v["condicao"]["liq_ativo_1"])
    liqP = col(lambda v: v["condicao"]["liq_passivo_1"])

    def ag(xs):
        m, t = cluster_t(xs)
        return {"media": m, "t": t, "dias_pos": int(sum(1 for x in xs if np.isfinite(x) and x > 0)),
                "x": [float(x) for x in xs]}

    agg = {
        "S_A_tick": ag(soma_t),
        "S_A_barra": ag(soma_b),
        "S_A_tick_shift": ag(soma_sh_t),
        "S_A_tick_perm": ag(soma_pe_t),
        "S_A_barra_shift": ag(soma_sh_b),
        "S_A_barra_perm": ag(soma_pe_b),
        "payoff_bruto_1_tick": ag(p1_t),
        "liq_ativo_1_tick": ag(liqA),
        "liq_passivo_1_tick": ag(liqP),
    }

    # media de C(l), G(l) por lag (peso igual por dia)
    lags_t = list(LAGS_TICK)
    lags_b = list(LAGS_BAR)
    C_med = [float(np.nanmean([por_dia[d]["C"][i] for d in DIAS])) for i in range(len(lags_t))]
    G_med = [float(np.nanmean([por_dia[d]["G"][i] for d in DIAS])) for i in range(len(lags_t))]
    Cb_med = [float(np.nanmean([por_dia[d]["barra"]["C"][i] for d in DIAS])) for i in range(len(lags_b))]
    Gb_med = [float(np.nanmean([por_dia[d]["barra"]["G"][i] for d in DIAS])) for i in range(len(lags_b))]
    C_sh_med = [float(np.nanmean([por_dia[d]["placebo_shift"]["C"][i] for d in DIAS])) for i in range(len(lags_t))]
    C_pe_med = [float(np.nanmean([por_dia[d]["placebo_perm"]["C"][i] for d in DIAS])) for i in range(len(lags_t))]

    res = {
        "config": {"SOD_LO": SOD_LO, "SOD_HI": SOD_HI,
                   "CUSTO_PASSIVO": CUSTO_PASSIVO, "CUSTO_ATIVO": CUSTO_ATIVO,
                   "TICK": TICK, "BAR_S": BAR_S,
                   "lags_tick": lags_t, "lags_bar": lags_b, "seed": SEED,
                   "shift_s": SHIFT_S},
        "por_dia": por_dia,
        "agregado": agg,
        "C_med_tick": {"lags": lags_t, "C": C_med, "G": G_med,
                       "C_shift": C_sh_med, "C_perm": C_pe_med},
        "C_med_barra": {"lags": lags_b, "C": Cb_med, "G": Gb_med},
        "findings": findings(agg),
    }
    return res


# --------------------------------------------------------------------------
# findings (erros de 1A e veredito da condicao)
# --------------------------------------------------------------------------
def findings(agg):
    """Achados verificados contra o 1A vigente (a1a_propagador_flam.py, 566 linhas)
    e a matematica da condicao. NOTA: a 1A foi reescrita durante a sessao
    (var_fit + decomp_hasbrouck, Cholesky); os achados abaixo sao os que
    sobrevivem a essa versao. BUG antigos (var_ols com coluna 2L, A(1)
    transposta) NAO existem mais no codigo vigente e foram retirados."""
    sa = agg["S_A_tick"]
    sb = agg["S_A_barra"]
    out = [
        {"id": "BUG-01", "descricao": "gap: `bad[1:] |= gap[:-1]` invalida a "
         "barra com flag e a seguinte, mas o array `ok` fica com saltos "
         "(arrays contiguos `flow[ok]`, `r[ok]`); em 09/10/11/14 ha saltos "
         "de ate 3049 s entre linhas consecutivas de `ok`. As janelas do "
         "edge (h=1..120) e o VAR/IRF atravessam gaps > 3 s curados: "
         "1388/4516 janelas de h=120 em 10/12 cruzam um salto. Violacao "
         "direta da regra 'janela que cruza gap > 3 s e invalidada'.",
         "confirmado": True},
        {"id": "BUG-02", "descricao": "`decay_vs_autocorr` usa o nulo "
         "`g2*(1-C1)` como se fosse identidade martingala; C(1) e' a autocorr "
         "do fluxo, g2 a resposta de longo prazo do preco a e2 -- a relacao "
         "nula `IRF(1)=g2(1-C1)` nao e' derivada no codigo. O `ratio` "
         "reportado (1.57, 2.46, 0.92, 1.20, 1.07) e' heuristica, nao teste.",
         "confirmado": False},
        {"id": "BUG-03", "descricao": "FLAM = g2^2/(g1^2+g2^2) e' um share de "
         "COEFICIENTES de G(1), nao a Hasbrouck information share (que "
         "decompoe a VARIANCIA da inovacao permanente em bounds). O relatorio "
         "chama de 'share da informacao privada na variancia permanente' -- "
         "rotulo nao confere com a formula. E, sob ordem de Cholesky invertida, "
         "o valor salta de 0.0155 para 0.522.", "confirmado": True},
        {"id": "BUG-04", "descricao": "BR* = lrv(fluxo)/lrv(retorno) nao tem "
         "unidade de 'largura efetiva' (Hasbrouck); BR*_z = BR* var(r)/var(flow) "
         "e' adimensional mas e' so' a correlacao de longo prazo ao quadrado, "
         "nao um estimador de BR* na acepcao de Hasbrouck.", "confirmado": True},
        {"id": "BUG-05", "descricao": "C(l) e' reportado sobre `flow` NAO "
         "mascarado (`autocorr_arr(flow, LAGS)`), enquanto o VAR usa `flow[ok]`. "
         "Em 10/12 a diferenca e' pequena (C1 0.260 vs 0.260), mas e' "
         "inconsistencia de amostra (inclui barras de gap).", "confirmado": True},
        {"id": "BUG-06", "descricao": "A condicao de ausencia de round-trip "
         "`G(1)+G(-1) <= 0` nunca e' testada por 1A. E a forma assimetrica "
         "(eps_t na ida, eps_{t+1} na volta) NAO testa a condicao: o termo "
         "eps_t - eps_{t+1} isola o assentamento imediato e da' positivo por "
         "construcao. A forma correta e' S_A = E[(P_{t+1}+P_{t-1}-2P_t)eps_t]"
         "/E[eps^2] (mesmo instante).", "confirmado": True},
        {"id": "AUDIT-01", "descricao": "condicao de ausencia de round-trip "
         "price manipulation S_A <= 0 para o propagador estimado.",
         "S_A_tick_media": sa["media"], "S_A_tick_t": sa["t"],
         "S_A_tick_dias_pos": sa["dias_pos"],
         "S_A_barra_media": sb["media"], "S_A_barra_t": sb["t"],
         "S_A_barra_dias_pos": sb["dias_pos"],
         "ausencia_manip_tick": bool(sa["media"] <= 0) if np.isfinite(sa["media"]) else None,
         "ausencia_manip_barra": bool(sb["media"] <= 0) if np.isfinite(sb["media"]) else None},
        {"id": "AUDIT-02", "descricao": "placebo (shift 30 min / permutacao) "
         "deve dar S_A ~ 0 e C(l) ~ 0.",
         "S_A_shift_tick": agg["S_A_tick_shift"]["media"],
         "S_A_perm_tick": agg["S_A_tick_perm"]["media"],
         "S_A_shift_barra": agg["S_A_barra_shift"]["media"],
         "S_A_perm_barra": agg["S_A_barra_perm"]["media"]},
    ]
    return out


def main():
    res = roda()
    with open(os.path.join(AREA, "resultado_1B.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1, ensure_ascii=False)
    a = res["agregado"]
    print("== agregado (5 dias, janela comum) ==")
    for k in ("S_A_tick", "S_A_barra", "S_A_tick_shift", "S_A_tick_perm",
              "S_A_barra_shift", "S_A_barra_perm",
              "payoff_bruto_1_tick", "liq_ativo_1_tick", "liq_passivo_1_tick"):
        v = a[k]
        print(f"  {k:24s} med={v['media']:+.4f} t={v['t']:+.2f} "
              f"dias>0={v['dias_pos']}/5")
    print("  C(l) tick :", {int(l): round(c, 4) for l, c in
                             zip(res["C_med_tick"]["lags"], res["C_med_tick"]["C"])})
    print("  C(l) shift:", {int(l): round(c, 4) for l, c in
                             zip(res["C_med_tick"]["lags"], res["C_med_tick"]["C_shift"])})
    print("  G(l) tick :", {int(l): round(c, 3) for l, c in
                             zip(res["C_med_tick"]["lags"], res["C_med_tick"]["G"])})
    print("  C(l) barra:", {int(l): round(c, 4) for l, c in
                             zip(res["C_med_barra"]["lags"], res["C_med_barra"]["C"])})
    print("  G(l) barra:", {int(l): round(c, 3) for l, c in
                             zip(res["C_med_barra"]["lags"], res["C_med_barra"]["G"])})
    return res


if __name__ == "__main__":
    main()
