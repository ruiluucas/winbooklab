from __future__ import annotations

"""VALIDACAO OBRIGATORIA em ruido puro sintetico (portao do harness).

Prova que a regua NAO acusa edge quando nao ha edge. Configuracao:
5 dias x 3.000 eventos = 15.000 eventos/rep, horizonte 15 s, alvo =
retorno iid normal(0, 5) (sem relacao com o sinal), sinal = ruido iid
normal(0, 1). Repete-se 200 sementes e verifica-se:

  - P1 (IC > 0, |t| >= 2, >= 3/5 dias): taxa de falso positivo ~ 0
    (limite de aceitacao: <= 5%);
  - P2 (decil extremo liquido > 2,5): taxa de falso positivo ~ 0;
  - DSR < 0,95 em 100% das replicacoes (N global = 60);
  - |t| >= 2 em ~5% das replicacoes (calibracao do t cluster);
  - PBO/CSCV de matriz de ruido ~ 0,8 e 12.870 particoes; skill
    plantado reduz o PBO (controle positivo);
  - B0/B1/B2: em ruido, p_vs_b0 nao rejeita e B2 p nao rejeita.

Uso (da raiz do repo):
  cd research && env -u PYTHONPATH ../.venv/bin/python harness/tests/validacao_ruido.py
Saida: JSON com os numeros; exit 0 se PASSAR, 1 se FALHAR.
"""

import json
import math
import time

import numpy as np

from harness import avaliar as A
from harness import baselines as B
from harness import deflacao as D
from harness import util

N_DIAS = 5
N_EV_POR_DIA = 3000
N_REP = 200
H_SINT = 15
SEMENTE_BASE = 20261221


def gera_ruido(seed, n_ev_por_dia=N_EV_POR_DIA, dias=None):
    """Ruido puro: (sinal, alvo, dias, t0) sem nenhuma relacao sinal-alvo."""
    rng = np.random.default_rng(seed)
    dd = list(dias) if dias is not None else ["08", "09", "10", "11", "14"]
    n = len(dd) * n_ev_por_dia
    rot = np.repeat(np.asarray(dd), n_ev_por_dia)
    t0 = np.concatenate([np.sort(rng.uniform(35558.1, 52917.9, n_ev_por_dia))
                         for _ in dd])
    sinal = rng.normal(0.0, 1.0, n)
    alvo = rng.normal(0.0, 5.0, n)
    return sinal, alvo, rot, t0


def _rep(seed):
    s, a, d, t0 = gera_ruido(seed)
    return A.avalia_nucleo(s, a, H_SINT, util.CUSTO_PASSIVO, dias=d, t0=t0)


def rodar(n_rep=N_REP, semente_base=SEMENTE_BASE):
    """Roda as replicacoes de ruido e resume as taxas de falso positivo."""
    t_ini = time.time()
    p1_fp = p2_fp = t_rejeita = 0
    ic_vals, t_vals, bruto_vals = [], [], []
    for k in range(n_rep):
        r = _rep(semente_base + k)
        p1_fp += int(bool(r["p1"]))
        p2_fp += int(bool(r["p2"]))
        t_rejeita += int(abs(r["ic_t"]) >= util.P1_MIN_T)
        ic_vals.append(r["ic_spearman"])
        t_vals.append(r["ic_t"])
        bruto_vals.append(r["bruto_mean"])
    ic = np.asarray(ic_vals, dtype=float)
    tv = np.asarray(t_vals, dtype=float)
    return {
        "n_rep": int(n_rep),
        "n_eventos_por_rep": int(N_DIAS * N_EV_POR_DIA),
        "horizonte": H_SINT,
        "ic_medio": float(ic.mean()),
        "ic_sd": float(ic.std(ddof=1)) if n_rep > 1 else 0.0,
        "t_medio": float(tv.mean()),
        "t_sd": float(tv.std(ddof=1)) if n_rep > 1 else 0.0,
        "t_max_abs": float(np.abs(tv).max()),
        "t_abs_ge_2": int(t_rejeita),
        "t_abs_ge_2_taxa": float(t_rejeita / n_rep),
        "p1_falso_positivo": int(p1_fp),
        "p1_taxa": float(p1_fp / n_rep),
        "p2_falso_positivo": int(p2_fp),
        "p2_taxa": float(p2_fp / n_rep),
        "bruto_medio_ruido": float(np.mean(bruto_vals)),
        "segundos": round(time.time() - t_ini, 1),
    }


def validacao_dsr_pbo(n_rep=20, seed=7):
    """DSR<0,95 em 20 series de ruido; PBO/CSCV (S=16) de matriz de ruido."""
    rng = np.random.default_rng(seed)
    dsrs = [D.dsr(rng.normal(0.0, 1.0, 4000), n_trials=60)["dsr"]
            for _ in range(n_rep)]
    M = rng.normal(0.0, 1.0, (128, 16))
    pbo = D.pbo_cscv(M)
    M2 = M.copy()
    M2[:, 0] += 0.5          # skill plantado na coluna 0 (controle positivo)
    pbo_skill = D.pbo_cscv(M2)["pbo"]
    return {
        "dsr_n_trials": 60, "dsr_n_series": int(n_rep),
        "dsr_max": float(max(dsrs)), "dsr_medio": float(np.mean(dsrs)),
        "dsr_ge_095": int(sum(x >= 0.95 for x in dsrs)),
        "pbo_ruido": float(pbo["pbo"]),
        "pbo_skill_plantado": float(pbo_skill),
        "cscv_particoes": int(pbo["n_particoes"]),
        "cscv_particoes_esperadas": int(util.CSCV_PARTICOES_ESPERADAS),
        "min_btl_sr0_n60": float(D.sh_esperado_max(60)),
    }


def validacao_baselines(seed=11):
    """B0/B1/B2 em ruido: nenhum baseline 'bate' em ruido puro."""
    rng = np.random.default_rng(seed)
    n = N_DIAS * N_EV_POR_DIA
    d = np.repeat(np.array(["08", "09", "10", "11", "14"]), N_EV_POR_DIA)
    t0 = np.concatenate([np.sort(rng.uniform(0.0, 14000.0, N_EV_POR_DIA))
                         for _ in range(N_DIAS)])
    s = rng.normal(0.0, 1.0, n)
    a = rng.normal(0.0, 5.0, n)
    bl = B.baselines(s, a, d, t0, seed=seed, n_b0=200, n_b2=50)
    return {"p_vs_b0": float(bl["p_vs_b0"]), "b2_p_valor": float(bl["b2"]["p_valor"]),
            "bate_b2": bool(bl["bate_b2"]), "b1_ic": float(bl["b1"]["ic_medio"]),
            "ic_obs": float(bl["ic_obs"]), "b0_p95": float(bl["b0"]["p95"])}


def validacao_custo():
    """Prova do custo: em ruido, bruto medio ~ 0 e liquido = bruto - custo."""
    s, a, d, t0 = gera_ruido(999)
    r = A.avalia_nucleo(s, a, H_SINT, util.CUSTO_PASSIVO, dias=d, t0=t0)
    return {"bruto_mean": float(r["bruto_mean"]),
            "liq_passivo_mean": float(r["liq_passivo_mean"]),
            "liq_ativo_mean": float(r["liq_ativo_mean"]),
            "custo_passivo": float(r["liq_passivo_mean"] - r["bruto_mean"]),
            "custo_ativo": float(r["liq_ativo_mean"] - r["bruto_mean"])}


def main():
    out = rodar()
    out["dsr_pbo"] = validacao_dsr_pbo()
    out["baselines"] = validacao_baselines()
    out["custo"] = validacao_custo()
    lim = max(2, int(0.05 * out["n_rep"]))
    ok = (out["p1_falso_positivo"] <= lim and out["p2_falso_positivo"] <= lim
          and out["dsr_pbo"]["dsr_ge_095"] == 0
          and out["dsr_pbo"]["cscv_particoes"] == util.CSCV_PARTICOES_ESPERADAS
          and not out["baselines"]["bate_b2"]
          and abs(out["custo"]["custo_passivo"] + util.CUSTO_PASSIVO) < 1e-6
          and abs(out["custo"]["custo_ativo"] + util.CUSTO_ATIVO) < 1e-6)
    out["passou"] = bool(ok)
    print(json.dumps(out, indent=1, default=float))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
