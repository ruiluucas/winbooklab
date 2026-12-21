"""8A — validacao Monte Carlo da biblioteca `epistemologia.py`.

Roda sob H0 (sem edge) e H1 (edge plantado), independente e correlacionada,
G=5 clusters. Grava `resultado_8A.json` e `manifest_8A.jsonl`.

Uso (da raiz do repo):
    env -u PYTHONPATH .venv/bin/python research/paralelo_teoria/area_8/mc_validacao.py

Nada aqui inventa dado: tudo e Monte Carlo com semente fixa (42).
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from research.paralelo_teoria.area_8 import epistemologia as E  # noqa: E402

SEED = 42
AREA = os.path.dirname(os.path.abspath(__file__))
SAIDA = os.path.join(AREA, "resultado_8A.json")
MANIFEST = os.path.join(os.path.dirname(AREA), "manifest_8A.jsonl")


def _seed(*parts):
    """Semente deterministica a partir de (bloco, i)."""
    h = 1469598103934665603
    for p in (SEED,) + parts:
        for ch in str(p):
            h ^= ord(ch)
            h = (h * 1099511628211) & 0xFFFFFFFFFFFFFFFF
    return h % (2 ** 31 - 1)


def _corr_gauss(T, S, rho, rng):
    Z = rng.standard_normal((T, S))
    if rho > 0:
        F = rng.standard_normal((T, 1))
        Z = math.sqrt(1.0 - rho) * Z + math.sqrt(rho) * F
    return Z


# ---------------------------------------------------------------------------
# 1. DSR: FP sob H0 (independe / correlacionada) e poder sob H1
# ---------------------------------------------------------------------------
def mc_dsr(n_rep=200, T=252, S=16, rho=0.0):
    """FP do DSR sob H0 com as DUAS convencoes de escala de SR0.

    - `padrao` (harness): SR0 = E[max] (unidades padronizadas, 1.80 p/ N=16)
      comparado com SR por obs — exige SR_obs > 1.80 (t~28 anualizado),
      por isso FP~0 (conservador / dimensao mista).
    - `por_obs` (correta): SR0 = E[max]/sqrt(T) (0.113 p/ N=16, T=252)
      comparado com SR por obs — taxa nominal.
    """
    fp_pad = fp_obs = fp_ing = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("dsr", rho, i))
        M = _corr_gauss(T, S, rho, rng)
        srs = np.array([E.sharpe(M[:, j]) for j in range(S)])
        col = int(np.argmax(srs))
        if E.dsr(M[:, col], n_trials=S)["dsr"] >= 0.95:
            fp_pad += 1
        if E.dsr(M[:, col], n_trials=S, var_sr=1.0 / T,
                 escala="por_obs")["dsr"] >= 0.95:
            fp_obs += 1
        if srs[col] * math.sqrt(T) >= 1.96:   # ing. sem deflacao
            fp_ing += 1
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho,
            "fp_dsr_padrao": fp_pad / n_rep,
            "fp_dsr_por_obs": fp_obs / n_rep,
            "fp_ingenuo_sem_deflacao": fp_ing / n_rep}


def mc_dsr_poder(n_rep=100, T=252, S=16, rho=0.0, sk=0.5):
    """Poder com a escala `por_obs` (correta): a config 0 tem media +sk."""
    hit_pad = hit_obs = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("dsrP", rho, sk, i))
        M = _corr_gauss(T, S, rho, rng)
        M[:, 0] += sk
        srs = np.array([E.sharpe(M[:, j]) for j in range(S)])
        col = int(np.argmax(srs))
        if E.dsr(M[:, col], n_trials=S)["dsr"] >= 0.95:
            hit_pad += 1
        if E.dsr(M[:, col], n_trials=S, var_sr=1.0 / T,
                 escala="por_obs")["dsr"] >= 0.95:
            hit_obs += 1
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho, "skill": sk,
            "potencia_dsr_padrao": hit_pad / n_rep,
            "potencia_dsr_por_obs": hit_obs / n_rep}


# ---------------------------------------------------------------------------
# 2. MinBTL prospectivo
# ---------------------------------------------------------------------------
def min_btl_tabela():
    """T_min (anos) para N=1, N_global e N=1..200, com SR por obs."""
    rows = []
    for N in (1, 5, 16, 60, 200):
        sr0 = E.esperado_max_sr(N)
        for sr_hat in (0.05, 0.10, 0.20):
            o = E.min_btl(n_trials=N, sr_hat=sr_hat, T=252)
            rows.append({"n_trials": N, "sr_hat_por_obs": sr_hat,
                         "sr0_padronizado": sr0, "sr0_por_obs_252": sr0 / math.sqrt(252.0),
                         "t_min_obs": o["t_min_obs"], "anos_min": o["anos_min"]})
    return rows


# ---------------------------------------------------------------------------
# 3. PBO / CSCV
# ---------------------------------------------------------------------------
def mc_pbo(n_rep=60, T=1008, S=16, rho=0.0, s_blocos=16):
    pbos = np.zeros(n_rep)
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("pbo", rho, s_blocos, i))
        M = _corr_gauss(T, S, rho, rng)
        pbos[i] = E.pbo_cscv(M, s_blocos=s_blocos)["pbo"]
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho, "s_blocos": s_blocos,
            "n_particoes": E.n_particoes_cscv(s_blocos),
            "pbo_mean": float(pbos.mean()), "pbo_sd": float(pbos.std(ddof=1)),
            "pbo_q05": float(np.quantile(pbos, 0.05)),
            "pbo_q95": float(np.quantile(pbos, 0.95))}


def mc_pbo_skill(n_rep=30, T=1008, S=16, sk=0.5):
    pbos = np.zeros(n_rep)
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("pboS", sk, i))
        M = _corr_gauss(T, S, 0.0, rng)
        M[:, 0] += sk
        pbos[i] = E.pbo_cscv(M, s_blocos=16)["pbo"]
    return {"n_rep": n_rep, "T": T, "S": S, "skill": sk,
            "pbo_mean": float(pbos.mean()), "pbo_sd": float(pbos.std(ddof=1))}


def pbo_blocos_dia():
    """PBO com S compativel com o desenho de 5 dias -> 4 blocos (par).

    Explicao: CSCV exige S par; 5 dias viram 5 blocos (impar) -> descarta
    o ultimo e usa 4 blocos (C(4,2)=6 particoes). Tambem mostra S=16.
    """
    T, S = 1008, 16
    M = _corr_gauss(T, S, 0.0, np.random.default_rng(_seed("pboB", 0)))
    o4 = E.pbo_cscv(M, s_blocos=4)
    o16 = E.pbo_cscv(M, s_blocos=16)
    return {"S_blocos_4": {"pbo": o4["pbo"], "n_particoes": o4["n_particoes"]},
            "S_blocos_16": {"pbo": o16["pbo"], "n_particoes": o16["n_particoes"]},
            "nota": "5 dias -> 5 blocos (impar); CSCV usa 4 blocos = 6 particoes; "
                    "S=16 (12.870) e o CSCV classico"}


# ---------------------------------------------------------------------------
# 4. Stationary Bootstrap
# ---------------------------------------------------------------------------
def mc_sb(n_rep=200, T=500, rho=0.5):
    """FP do IC/t via SB sob AR(1) com media 0 (deve ficar ~5%)."""
    fp_sb = fp_iid = 0
    b_opus = []
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("sb", rho, i))
        e = rng.standard_normal(T)
        x = np.zeros(T)
        for t in range(1, T):
            x[t] = rho * x[t - 1] + e[t]
        b = E.sb_comprimento_otimo(x)
        b_opus.append(b)
        if E.sb_t_ic(x, b_opt=b, n_boot=299, seed=i)["p"] <= 0.05:
            fp_sb += 1
        sd = x.std(ddof=1)
        if abs(x.mean() / (sd / math.sqrt(T))) >= 1.96 if sd > 0 else False:
            fp_iid += 1
    return {"n_rep": n_rep, "T": T, "rho": rho,
            "fp_sb_ic": fp_sb / n_rep, "fp_iid": fp_iid / n_rep,
            "b_opt_mean": float(np.mean(b_opus)),
            "b_opt_sd": float(np.std(b_opus, ddof=1))}


# ---------------------------------------------------------------------------
# 5. HAC Bartlett
# ---------------------------------------------------------------------------
def mc_hac(n_rep=150, T=500, rho=0.5, lags=None):
    fp_hac = fp_iid = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("hac", rho, i))
        e = rng.standard_normal(T)
        x = np.zeros(T)
        for t in range(1, T):
            x[t] = rho * x[t - 1] + e[t]
        o = E.hac_bartlett(x, lags=lags)
        if abs(o["t"]) >= 1.96:
            fp_hac += 1
        sd = x.std(ddof=1)
        if sd > 0 and abs(x.mean() / (sd / math.sqrt(T))) >= 1.96:
            fp_iid += 1
    return {"n_rep": n_rep, "T": T, "rho": rho,
            "fp_hac": fp_hac / n_rep, "fp_iid": fp_iid / n_rep}


# ---------------------------------------------------------------------------
# 6. WCB (G=5)
# ---------------------------------------------------------------------------
def mc_wcb(n_rep=150, G=5, n_por_cluster=60, efeito=0.0):
    fp_w = fp_t = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("wcb", efeito, i))
        Y = rng.standard_normal((G, n_por_cluster))
        if efeito > 0:
            Y = Y + rng.standard_normal((G, 1)) * efeito
        flat = Y.reshape(-1)
        dias = np.repeat(np.arange(G), n_por_cluster)
        o = E.wcb(flat, dias, n_boot=299, seed=i)
        if o["p_wild"] <= 0.05:
            fp_w += 1
        mu, se, tt, _ = E.cluster_te(flat, dias)
        # t critico com G-1=4 g.l. bilateral 5% = 2.776
        if abs(tt) >= 2.776:
            fp_t += 1
    return {"n_rep": n_rep, "G": G, "n_por_cluster": n_por_cluster,
            "efeito_cluster": efeito, "fp_wcb": fp_w / n_rep,
            "fp_t_cluster_g4": fp_t / n_rep}


# ---------------------------------------------------------------------------
# 7. Multiplos testes
# ---------------------------------------------------------------------------
def mc_rc_spa(n_rep=200, T=252, S=16, rho=0.0):
    fp_rc = fp_spa = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("rcspa", rho, i))
        M = _corr_gauss(T, S, rho, rng)
        if E.reality_check_white(M, n_boot=299, seed=i)["p_rc"] <= 0.05:
            fp_rc += 1
        if E.hansen_spa(M, n_boot=299, seed=i)["p_spa"] <= 0.05:
            fp_spa += 1
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho,
            "fp_rc": fp_rc / n_rep, "fp_spa": fp_spa / n_rep}


def mc_stepm(n_rep=100, T=252, S=16, rho=0.0):
    fp_sm = fp_naive = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("stepm", rho, i))
        M = _corr_gauss(T, S, rho, rng)
        if E.romano_wolf_stepm(M, n_boot=299, seed=i)["n_rejected"] > 0:
            fp_sm += 1
        t, _ = E._studentized_stats(M, None)
        if np.any(np.abs(t) >= 1.96):
            fp_naive += 1
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho,
            "fp_stepm_fwer": fp_sm / n_rep, "fp_naive_any": fp_naive / n_rep}


def mc_mcs(n_rep=50, T=252, S=16, rho=0.0):
    """MCS: taxa media de sobreviventes e P(M* != todas) sob H0."""
    surv = []
    bad = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("mcs", rho, i))
        M = _corr_gauss(T, S, rho, rng)
        o = E.mcs(M, n_boot=299, seed=i, alpha=0.10)
        surv.append(o["n_survive"])
        bad += int(o["n_survive"] < S)
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho,
            "n_survive_mean": float(np.mean(surv)),
            "frac_elimina_alguma": bad / n_rep}


def mc_by(n_rep=100, T=252, S=16, rho=0.0, q=0.05):
    tot = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("by", rho, i))
        M = _corr_gauss(T, S, rho, rng)
        t, _ = E._studentized_stats(M, None)
        p = 2.0 * (1.0 - E.norm_cdf(np.abs(t)))
        tot += E.by_fdr(p, q=q)["rejected_count"]
    return {"n_rep": n_rep, "T": T, "S": S, "rho": rho,
            "fp_por_teste_BY": tot / (n_rep * S)}


def mc_by_poder(n_rep=60, T=252, S=16):
    """Poder do BY-FDR: 1 config com skill 0.5 (t ~ 8) deve ser detectado."""
    det = 0
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("byP", i))
        M = _corr_gauss(T, S, 0.0, rng)
        M[:, 0] += 0.5
        t, _ = E._studentized_stats(M, None)
        p = 2.0 * (1.0 - E.norm_cdf(np.abs(t)))
        if 0 in E.by_fdr(p, q=0.05)["rejected"]:
            det += 1
    return {"n_rep": n_rep, "T": T, "S": S, "skill": 0.5,
            "poder_BY_detecta": det / n_rep}


def mc_cluster_g5(n_rep=80, G=5, n_por_cluster=100, S=16):
    """RC/SPA/StepM com G=5 cluster de dia (o caso real do WIN).

    Matriz (G*n_por_cluster, S) com 5 clusters; dias = rotulo do cluster.
    Mide a taxa de FP por cluster bootstrap (WCB nos scores).
    """
    fp = {"rc": 0, "spa": 0, "stepm": 0}
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("cg5", i))
        Y = rng.standard_normal((G * n_por_cluster, S))
        dias = np.repeat(np.arange(G), n_por_cluster)
        fp["rc"] += E.reality_check_white(Y, n_boot=199, seed=i, dias=dias)["p_rc"] <= 0.05
        fp["spa"] += E.hansen_spa(Y, n_boot=199, seed=i, dias=dias)["p_spa"] <= 0.05
        fp["stepm"] += E.romano_wolf_stepm(Y, n_boot=199, seed=i, dias=dias)["n_rejected"] > 0
    return {"n_rep": n_rep, "G": G, "n_por_cluster": n_por_cluster, "S": S,
            "fp_rc": fp["rc"] / n_rep, "fp_spa": fp["spa"] / n_rep,
            "fp_stepm": fp["stepm"] / n_rep}


# ---------------------------------------------------------------------------
# 8. Validacao cruzada com research.harness.deflacao
# ---------------------------------------------------------------------------
def checa_harness(n_rep=10):
    diffs_p = []
    diffs_d = []
    from research.harness import deflacao as hd
    for i in range(n_rep):
        rng = np.random.default_rng(_seed("xcheck", i))
        M = rng.standard_normal((252, 16))
        diffs_p.append(abs(E.pbo_cscv(M)["pbo"] - hd.pbo_cscv(M)["pbo"]))
        diffs_d.append(abs(E.dsr(M[:, 0], n_trials=16)["dsr"]
                           - hd.dsr(M[:, 0], n_trials=16)["dsr"]))
    return {"n_rep": n_rep, "pbo_max_abs_diff": float(np.max(diffs_p)),
            "dsr_max_abs_diff": float(np.max(diffs_d)),
            "ok": bool(max(diffs_p) < 1e-12 and max(diffs_d) < 1e-12)}


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------
def main():
    out = {}
    out["dsr_h0_indep"] = mc_dsr(rho=0.0)
    out["dsr_h0_corr"] = mc_dsr(rho=0.5)
    out["dsr_poder"] = mc_dsr_poder(sk=0.5)
    out["minbtl"] = min_btl_tabela()
    out["pbo_h0_indep"] = mc_pbo(rho=0.0)
    out["pbo_h0_corr"] = mc_pbo(rho=0.5)
    out["pbo_skill"] = mc_pbo_skill()
    out["pbo_blocos"] = pbo_blocos_dia()
    out["sb"] = mc_sb()
    out["hac"] = mc_hac()
    out["wcb"] = mc_wcb(efeito=0.0)
    out["wcb_heterog"] = mc_wcb(efeito=1.0)
    out["rc_spa_h0_indep"] = mc_rc_spa(rho=0.0)
    out["rc_spa_h0_corr"] = mc_rc_spa(rho=0.5)
    out["stepm_h0_indep"] = mc_stepm(rho=0.0)
    out["stepm_h0_corr"] = mc_stepm(rho=0.5)
    out["cluster_g5_rc_spa_stepm"] = mc_cluster_g5()
    out["mcs_h0"] = mc_mcs()
    out["by_h0"] = mc_by()
    out["by_poder"] = mc_by_poder()
    out["xcheck_harness"] = checa_harness()
    out["_meta"] = {"seed": SEED, "agent_id": "8A", "area": "area_8",
                    "T_dsr": 252, "S": 16, "G": 5}
    with open(SAIDA, "w", encoding="utf-8") as f:
        json.dump(out, f, indent=2, sort_keys=True, ensure_ascii=False)
    print(f"gravado {SAIDA}")
    print(json.dumps(out, indent=2, sort_keys=True, default=str)[:4000])
    return out


if __name__ == "__main__":
    main()
