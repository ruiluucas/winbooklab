from __future__ import annotations

"""Volume Profile causal (POC/VAH/VAL/VWAP + Developing POC) no WINZ26, LODO 5 folds.

TUDO estritamente causal: a janela de perfil de t usa apenas ticks com ts<=t
(warm-up minimo WA=1800 s = 30 min; variante opcional WA=900 s = 15 min).

  Perfil: histograma de volume por bin de 5 pts (mids em pontos da economia
  sao enormes, mas o preco e' o do tick `last` do WIN, variacao 166740..168270).
  POC = bin de maior volume acumulado; VAH/VAL = bordas da area de valor 70%
  (expansao por volume a partir do POC ate 70% do total); VWAP = soma(last*vol)
  / soma(vol); Developing POC = POC da janela mais recente vs a anterior
  (inclinacao em pts/min: sinal de tendencia do POC).

  Delta de agressao: SO' ticks com lado valido no delta, i.e. delta = -(flags&96)
  com (flags&96) IN (0,96): soma vol se lado=+1, subtrai se lado=-1;
  volume PERMANECE no profile (mesmo peso para os dois lados).

DUAS HIPOTESES OPOSTAS (mesma janela, mesmo custo, mesmos horizontes):
  (a) REJEICAO na borda em equilibrio: Developing POC lateral (|slope| < thr)
      e preco tocando VAL (compra) ou VAH (venda) -> aposta no retorno a
      media (lado contrario ao toque).
  (b) ROMPIMENTO/ACEITACAO fora da VA: preco > VAH (ou < VAL) + VWAP
      alinhada (acima/abaixo) + Developing POC inclinado a favor
      -> aposta na continuacao (lado do rompimento).

Custos congelados (sanitizacao.py): BRUTO mid->mid; liq_A 7.56 (cruzando
spread); liq_B 2.56 (passivo+filha+catch-up). Execucao +100 ms. Sem cruzar
gap > 3 s. 1 posicao/vez (cooldown 30 s). Controle pareado (semente 42).
Saidas 60/180/300/600 s.

LODO 5 folds: limiares (|slope|, dist da borda, confirmacao) ajustados nos
4 dias de treino; o dia de teste nunca ve os proprios limiares.

Uso: env -u PYTHONPATH .venv/bin/python research/exp_vp_causal_lodo.py
Saida: research/exp_vp_causal_lodo.json
"""
import datetime as dt
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import cache_loader as C  # noqa: E402
import sanitizacao as S  # noqa: E402

DIAS = C.DIAS
HORIZ = (60.0, 180.0, 300.0, 600.0)
CD = 30.0
LAT = 0.1
EXPIRA = 10.0
CUSTO_A = S.CUSTO_ATIVO          # 7.56
CUSTO_B = S.CUSTO_PASSIVO        # 2.56
GAP_MAX = S.GAP_ALERTA_S         # 3.0
BIN = 5.0
VA_FRAC = 0.70
WA = 1800.0                      # warm-up: 30 min de perfil
REF_W = 900.0                    # janela do developing POC
REF_PREV = 1100.0                # inicio da janela anterior do developing POC
SEED = 42
TZ = dt.timezone(dt.timedelta(hours=-3))
SOD_LO = C.SOD_LO


def _sod(ts):
    d = dt.datetime.fromtimestamp(float(ts), TZ)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


class Dia:
    """Cache + pre-parados de execucao (trade_pnl do experimento_fora_da_caixa)."""

    __slots__ = ("dia", "n", "bts", "mid", "pb", "pa", "qb", "qa", "ts",
                 "last", "vol", "lado", "lado_delta", "sid", "gaps", "sod")

    def __init__(self, dia):
        d = C.carrega(dia)
        self.dia = dia
        self.n = d.n
        self.bts = d.bts
        self.mid = d.mid
        self.pb, self.qb, self.pa, self.qa = d.pb, d.qb, d.pa, d.qa
        self.ts = d.ts
        self.last = d.last
        self.vol = d.vol
        lado = d.lado()
        self.lado = lado
        f96 = d.flags & 96
        valido = (f96 == 0) | (f96 == 96)
        self.lado_delta = np.where(valido, lado, 0).astype(np.int8)
        self.sod = np.array([_sod(t) for t in self.ts], dtype=np.float64)
        self.gaps = S.gaps(list(self.bts), GAP_MAX)
        self.sid = np.full(self.n, -1, dtype=np.int32)

    def no_gap(self, t0, t1):
        for g0, g1 in self.gaps:
            if t0 <= g1 and t1 >= g0:
                return False
        return True

    def mid_h(self, t_exec, h):
        j = int(np.searchsorted(self.bts, t_exec + h))
        return None if j >= self.n else float(self.mid[j])

    def exec_b(self, i, lado):
        """Execucao passiva (bid/ask do proprio lado) + catch-up +100 ms."""
        n = self.n
        t0 = float(self.bts[i])
        j0 = min(int(np.searchsorted(self.bts, t0 + LAT)), n - 1)
        p_ent = float(self.pb[j0, 0] if lado > 0 else self.pa[j0, 0])
        q = float(self.qb[j0, 0] if lado > 0 else self.qa[j0, 0])
        if p_ent <= 0 or q <= 0:
            return (float(self.pa[j0, 0] if lado > 0 else self.pb[j0, 0]),
                    float(self.bts[j0]))
        a = int(np.searchsorted(self.ts, t0 + LAT))
        b = int(np.searchsorted(self.ts, t0 + LAT + EXPIRA))
        for m in range(a, min(b, len(self.ts))):
            j = min(int(np.searchsorted(self.bts, self.ts[m])), n - 1)
            if (lado > 0 and self.pb[j, 0] < p_ent) or (lado < 0 and self.pa[j, 0] > p_ent):
                return p_ent, float(self.ts[m])
            if self.last[m] == p_ent:
                if (lado > 0 and self.lado[m] < 0) or (lado < 0 and self.lado[m] > 0):
                    q -= self.vol[m]
                if q <= 0:
                    return p_ent, float(self.ts[m])
        jc = min(int(np.searchsorted(self.bts, t0 + LAT + EXPIRA + LAT)), n - 1)
        px = float(self.pa[jc, 0] if lado > 0 else self.pb[jc, 0])
        return px, float(self.bts[jc])


def trade_pnl(dia, i, lado, h):
    """(bruto, liq_A, liq_B) por unidade; None se cruza gap ou sem mid futuro."""
    t0 = float(dia.bts[i])
    if not dia.no_gap(t0, t0 + LAT + h):
        return None
    j0 = min(int(np.searchsorted(dia.bts, t0 + LAT)), dia.n - 1)
    ta = float(dia.bts[j0])
    m = dia.mid_h(ta, h)
    if m is None:
        return None
    pa_a = float(dia.pa[j0, 0] if lado > 0 else dia.pb[j0, 0])
    bruto = (m - pa_a) * lado
    pa_b, tb = dia.exec_b(i, lado)
    if not dia.no_gap(t0, tb + h):
        return None
    m_b = dia.mid_h(tb, h)
    liq_b = None if m_b is None else (m_b - pa_b) * lado - CUSTO_B
    return bruto, bruto - CUSTO_A, liq_b


def resumo(vals):
    v = [x for x in vals if x is not None]
    if not v:
        return {"n": 0, "acerto": None, "bruto": None, "liq_A": None,
                "liq_B": None, "med": None}
    a = np.asarray(v, dtype=float)
    return {"n": int(len(a)), "acerto": float((a > 0).mean()),
            "bruto": float(a.mean()), "med": float(np.median(a)), "liq_A": None,
            "liq_B": None}


def controle(dia, idxs, h, seed=SEED):
    """Controle pareado: lado aleatorio no mesmo instante i (semente 42)."""
    rng = np.random.default_rng(seed + int(h))
    out = []
    for i in idxs:
        lado = 1 if rng.random() < 0.5 else -1
        t = trade_pnl(dia, int(i), lado, h)
        if t:
            out.append(t[0])
    return resumo(out)


def sel_cd(dia, idxs, cd=CD):
    out, last = [], -1e9
    for i in idxs:
        t = dia.bts[i]
        if t - last >= cd:
            out.append(int(i))
            last = t
    return out


# --------------------------------------------------------------------------
# Perfil causal (POC / VAH / VAL / VWAP) e Developing POC
# --------------------------------------------------------------------------
def _poc_curto(hist_ref, hist_prev, b0, ref_w):
    """Slope do developing POC entre [t-2*ref_w, t-ref_w] e [t-ref_w, t]."""
    def poc_de(h):
        idx = int(np.argmax(h))
        return None if h[idx] <= 0 else float((idx + b0) * BIN + BIN / 2.0)
    pr, pp = poc_de(hist_ref), poc_de(hist_prev)
    if pr is None or pp is None:
        return float("nan")
    return (pr - pp) / (ref_w / 60.0)


class _Janela:
    """Histograma deslizante causal [t_ini, t_fim) sobre bins de preco.

    Cada janela e' independente: mantem o proprio cursor inferior `lo` e o
    proprio cursor superior `hi` (indice do primeiro tick com ts >= t_fim).
    Nenhum tick e' somado/removido duas vezes. `t_fim` normalmente e' t; para
    a janela anterior do developing POC usamos t_fim = t - rw.
    """

    __slots__ = ("bins", "vol", "last", "ts", "b0", "nb", "hist", "pv", "v",
                 "lo", "hi")

    def __init__(self, bins, vol, last, ts, b0, nb):
        self.bins, self.vol, self.last, self.ts = bins, vol, last, ts
        self.b0, self.nb = b0, nb
        self.hist = np.zeros(nb, dtype=np.float64)
        self.pv = 0.0
        self.v = 0.0
        self.lo = 0
        self.hi = 0

    def _soma(self, j, sgn):
        b = self.bins[j]
        v = self.vol[j] * sgn
        self.hist[b] += v
        self.v += v
        self.pv += self.last[j] * v

    def avanca(self, t_ini, t_fim):
        """Recomputa (t_ini, t_fim): tira < t_ini e >= t_fim, soma o que entrou."""
        ts = self.ts
        while self.lo < self.hi and ts[self.lo] < t_ini:
            self._soma(self.lo, -1.0)
            self.lo += 1
        while self.hi > self.lo and ts[self.hi - 1] >= t_fim:
            self.hi -= 1
            self._soma(self.hi, -1.0)
        j = self.hi
        while j < len(ts) and ts[j] < t_fim:
            if ts[j] >= t_ini:
                self._soma(j, 1.0)
            self.hi = j + 1
            j += 1
        self.hi = max(self.hi, self.lo)

    def poc(self):
        idx = int(np.argmax(self.hist))
        if self.hist[idx] <= 0:
            return float("nan")
        return float((idx + self.b0) * BIN + BIN / 2.0)


def _atualiza_perfil(i, t_ref, wa, rw, jan, cor, prev, out):
    """Uma iteracao do laco causal: atualiza as 3 janelas e grava o perfil.

    Janelas independentes:
      jan  = [t-wa, t)     (perfil longo: POC/VAH/VAL/VWAP)
      cor  = [t-rw, t)     (developing POC corrente)
      prev = [t-2rw, t-rw) (developing POC anterior)
    """
    jan.avanca(t_ref - wa, t_ref)
    cor.avanca(t_ref - rw, t_ref)
    prev.avanca(t_ref - 2.0 * rw, t_ref - rw)
    ts = jan.ts
    k = cor.hi
    # warm-up: a janela do perfil precisa cobrir ~wa
    if jan.lo >= k or ts[k - 1] - ts[jan.lo] < wa * 0.95:
        return
    tot = jan.hist.sum()
    if tot <= 0:
        return
    out["poc"][i], out["val"][i], out["vah"][i] = _poc_va(jan.hist, jan.b0, tot)
    if jan.v > 0:
        out["vwap"][i] = jan.pv / jan.v
    if cor.v > 0 and prev.v > 0:
        pr, pp = cor.poc(), prev.poc()
        out["poc_ref"][i], out["poc_prev"][i] = pr, pp
        out["slope"][i] = (pr - pp) / (rw / 60.0)


def perfil_causal(dia, wa=WA, ref_w=REF_W):
    """Para cada snapshot i: POC, VAH, VAL, VWAP, slope do developing POC.

    Usa somente ticks com ts <= ts_ref i (causal). O histograma e' mantido
    por bin de 5 pts sobre os precos `last` (o preco negociado); o VWAP usa
    last*vol. Retorna arrays (n,) com NaN onde o warm-up nao completou.

    Developing POC: POC da janela curta [t-ref_w, t] comparado ao POC da
    janela anterior [t-ref_w-2*ref_w, t-ref_w]; slope em pts/min.
    """
    n = dia.n
    ts, last, vol = dia.ts, dia.last, dia.vol
    if len(ts) == 0:
        return _nans(n)
    b0 = int(np.floor(last.min() / BIN)) - 1
    b1 = int(np.ceil(last.max() / BIN)) + 1
    nb = b1 - b0 + 1
    bins = np.floor(last / BIN).astype(np.int64) - b0
    jan = _Janela(bins, vol, last, ts, b0, nb)
    cor = _Janela(bins, vol, last, ts, b0, nb)
    prev = _Janela(bins, vol, last, ts, b0, nb)
    out = _nans(n)
    for i in range(n):
        _atualiza_perfil(i, dia.bts[i], wa, ref_w, jan, cor, prev, out)
    return {"poc": out["poc"], "vah": out["vah"], "val": out["val"],
            "vwap": out["vwap"], "slope": out["slope"],
            "poc_ref": out["poc_ref"], "poc_prev": out["poc_prev"]}


def _nans(n):
    return {k: np.full(n, np.nan) for k in
            ("poc", "vah", "val", "vwap", "slope", "poc_ref", "poc_prev")}


def _poc(hist, b0):
    idx = int(np.argmax(hist))
    if hist[idx] <= 0:
        return float("nan")
    return float((idx + b0) * BIN + BIN / 2.0)


def _poc_va(hist, b0, tot, frac=VA_FRAC):
    """POC e bordas da area de valor (expansao por volume a partir do POC)."""
    poc_i = int(np.argmax(hist))
    if hist[poc_i] <= 0:
        return float("nan"), float("nan"), float("nan")
    lo, hi = poc_i, poc_i
    acc = hist[poc_i]
    alvo = frac * tot
    nb = len(hist)
    while acc < alvo and (lo > 0 or hi < nb - 1):
        v_lo = hist[lo - 1] if lo > 0 else -1.0
        v_hi = hist[hi + 1] if hi < nb - 1 else -1.0
        if v_lo >= v_hi and lo > 0:
            lo -= 1
            acc += hist[lo]
        elif hi < nb - 1:
            hi += 1
            acc += hist[hi]
        else:
            break
    return (float((poc_i + b0) * BIN + BIN / 2.0),
            float((lo + b0) * BIN),
            float((hi + b0 + 1) * BIN))


# --------------------------------------------------------------------------
# Sinalizacao das duas hipoteses (por dia, por fold)
# --------------------------------------------------------------------------
def c_terc(series_list):
    """Limiares (p33, p67) de um conjunto de series (treino apenas)."""
    a = np.concatenate([s[np.isfinite(s)] for s in series_list if np.isfinite(s).any()])
    if len(a) < 10:
        return None, None
    return float(np.percentile(a, 33)), float(np.percentile(a, 67))


def sel_cd_lado(dia, cands, cd=CD):
    """Cooldown por lado: mantem 1 posicao por vez em cada direcao."""
    out, last = [], {1: -1e9, -1: -1e9}
    for i, lado in cands:
        t = dia.bts[i]
        if t - last[lado] >= cd:
            out.append((int(i), int(lado)))
            last[lado] = t
    return out


def candidatos_rejeicao(dia, prof, thr_slope, tol):
    """(a) rejeicao na borda em equilibrio: POC lateral + preco na borda VA.

    lado = -1 quando o preco toca VAL (aposta no retorno p/ cima),
    +1 quando toca VAH. O preco precisa estar a <= tol * largura da VA
    da borda tocada, dentro da area de valor.
    """
    out = []
    p = prof["poc"]
    for i in range(dia.n):
        if not np.isfinite(p[i]) or not np.isfinite(prof["slope"][i]):
            continue
        if abs(prof["slope"][i]) >= thr_slope:
            continue
        px = dia.mid[i]
        va_l, va_h = prof["val"][i], prof["vah"][i]
        larg = max(va_h - va_l, BIN)
        if va_l - BIN <= px <= va_l + tol * larg:
            out.append((i, -1))
        elif va_h - tol * larg <= px <= va_h + BIN:
            out.append((i, 1))
    return out


def candidatos_rompimento(dia, prof, thr_slope, tol):
    """(b) aceitacao fora da VA: preco > VAH ou < VAL, VWAP alinhada e
    developing POC inclinado a favor (slope com o sinal da ruptura).

    Preco a >= tol * largura da VA alem da borda; VWAP do mesmo lado.
    """
    out = []
    p = prof["poc"]
    for i in range(dia.n):
        if not np.isfinite(p[i]) or not np.isfinite(prof["slope"][i]):
            continue
        if abs(prof["slope"][i]) < thr_slope:
            continue
        px, vw = dia.mid[i], prof["vwap"][i]
        if not np.isfinite(vw):
            continue
        larg = max(prof["vah"][i] - prof["val"][i], BIN)
        d_vah = px - prof["vah"][i]
        d_val = prof["val"][i] - px
        if d_vah >= tol * larg and vw < px and prof["slope"][i] > 0:
            out.append((i, 1))
        elif d_val >= tol * larg and vw > px and prof["slope"][i] < 0:
            out.append((i, -1))
    return out


# --------------------------------------------------------------------------
# Avaliacao
# --------------------------------------------------------------------------
def eval_frente(dia, sel, h):
    br, la, lb, ids = [], [], [], []
    for i, lado in sel:
        t = trade_pnl(dia, i, lado, h)
        if t:
            br.append(t[0])
            la.append(t[1])
            lb.append(t[2])
            ids.append(i)
    r_b = resumo(br)
    r_la = resumo(la)
    r_lb = resumo(lb)
    ctrl = controle(dia, ids, h)
    alpha = (None if r_la["bruto"] is None or ctrl["bruto"] is None
             else r_la["bruto"] - ctrl["bruto"])
    return {"n": r_la["n"], "acerto": r_la["acerto"],
            "bruto": r_b["bruto"], "liq_A": r_la["bruto"], "liq_B": r_lb["bruto"],
            "alpha": alpha, "ctrl_n": ctrl["n"], "ctrl_bruto": ctrl["bruto"]}


def linha(dia, sel_h):
    """Avalia numa lista ja' filtrada por cooldown, em todos os horizontes."""
    return {f"h{int(h)}": eval_frente(dia, sel_h, h) for h in HORIZ}


# grade de hiperparametros (ajustada SO' no treino de cada fold)
GRADE_THR_SLOPE = (2.0, 6.0, 14.0, 25.0)     # |slope| developing POC (pts/min)
GRADE_TOL = (0.05, 0.15, 0.30)               # fracao da largura da VA


def fit_hiperparams(treino, dias, profs):
    """Escolhe (thr_slope, tol) maximizando liq_A no treino, para cada hipotese.

    Ajuste apenas nos 4 dias de treino: o dia de teste nao participa.
    Retorna {"rejeicao": (thr, tol), "rompimento": (thr, tol)}.
    """
    melhor = {}
    for nome, fn in (("rejeicao", candidatos_rejeicao),
                     ("rompimento", candidatos_rompimento)):
        best = (-1e9, 2.0, 0.15)
        for thr in GRADE_THR_SLOPE:
            for tol in GRADE_TOL:
                acc = []
                for dd in treino:
                    sel = sel_cd_lado(dias[dd], fn(dias[dd], profs[dd], thr, tol))
                    for h in HORIZ:
                        r = eval_frente(dias[dd], sel, h)
                        if r["liq_A"] is not None:
                            acc.append(r["liq_A"])
                if not acc:
                    continue
                obj = float(np.mean(acc))
                if obj > best[0]:
                    best = (obj, thr, tol)
        melhor[nome] = (best[1], best[2])
    return melhor


def _agrega(out):
    """Agrega por hipotese e horizonte: n, acerto, bruto, liq_A, liq_B, alpha.

    Media ponderada por n (cada dia contribui com o seu numero de trades);
    alpha usa os dias em que existe controle (todos).
    """
    soma = {}
    for nome in ("rejeicao", "rompimento"):
        soma[nome] = {}
        for h in HORIZ:
            hh = f"h{int(h)}"
            acc = {"n": 0, "acerto": 0.0, "bruto": 0.0, "liq_A": 0.0,
                   "liq_B": 0.0, "alpha": 0.0, "na": 0}
            for row in out["por_dia"].values():
                r = row[nome]["por_h"][hh]
                if not r["n"]:
                    continue
                n = r["n"]
                acc["n"] += n
                for k in ("acerto", "bruto", "liq_A", "liq_B"):
                    acc[k] += (r[k] or 0.0) * n
                if r["alpha"] is not None:
                    acc["alpha"] += r["alpha"] * n
                    acc["na"] += n
            if acc["n"] == 0:
                soma[nome][hh] = {"n": 0}
                continue
            res = {"n": acc["n"]}
            for k in ("acerto", "bruto", "liq_A", "liq_B"):
                res[k] = acc[k] / acc["n"]
            res["alpha"] = (acc["alpha"] / acc["na"]) if acc["na"] else None
            soma[nome][hh] = res
    return soma


def main(argv=None):
    dias = {}
    profs = {}
    for dd in DIAS:
        dias[dd] = Dia(dd)
        profs[dd] = perfil_causal(dias[dd])
        print(f"carregado {dd}: n={dias[dd].n} ticks={len(dias[dd].ts)}", flush=True)

    out = {"meta": {"horizontes": list(HORIZ), "bin": BIN, "va_frac": VA_FRAC,
                    "warmup_s": WA, "ref_w_s": REF_W, "cooldown_s": CD,
                    "semente": SEED, "custo_A": CUSTO_A, "custo_B": CUSTO_B,
                    "gap_max_s": GAP_MAX,
                    "delta": "(flags&96) IN (0,96) com lado valido; volume fica",
                    "repr": "bruto mid->mid; liq_A=bruto-7.56; liq_B passivo-2.56",
                    "lodo": "5 folds 4->1, hiperparams ajustados so' no treino",
                    "variante_warmup_15min": "WA=900 (nao usado nesta run)"},
           "por_dia": {}}
    for dd in DIAS:
        d = dias[dd]
        prof = profs[dd]
        nozz = int(np.sum(np.isfinite(prof["poc"])))
        treino = [x for x in DIAS if x != dd]
        hp = fit_hiperparams(treino, dias, profs)
        row = {"n_valido": nozz, "hiper": {k: {"thr_slope": v[0], "tol": v[1]}
                                           for k, v in hp.items()}}
        for nome, fn in (("rejeicao", candidatos_rejeicao),
                         ("rompimento", candidatos_rompimento)):
            thr, tol = hp[nome]
            sel = sel_cd_lado(d, fn(d, prof, thr, tol))
            row[nome] = {"thr_slope": thr, "tol": tol, "n_cands": len(sel),
                         "por_h": linha(d, sel)}
            h60 = row[nome]["por_h"]["h60"]
            print(f"{dd} {nome} thr={thr} tol={tol} n={len(sel)} "
                  f"h60 acerto={h60['acerto']} liqA={h60['liq_A']} "
                  f"alpha={h60['alpha']}", flush=True)
        out["por_dia"][dd] = row
    out["agregado"] = _agrega(out)
    for nome in ("rejeicao", "rompimento"):
        for hh, r in out["agregado"][nome].items():
            print(f"AGR {nome} {hh} {r}", flush=True)

    with open(os.path.join(RAIZ, "research", "exp_vp_causal_lodo.json"), "w") as fh:
        json.dump(out, fh, default=float, indent=1)
    print("\n-> research/exp_vp_causal_lodo.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
