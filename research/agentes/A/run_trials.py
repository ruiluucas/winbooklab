"""Agente A — trials pre-registrados (A1..A5), regua unica do harness.

Contrato: uma chamada `H.avaliar(..., agente='A', hipotese=...)` por trial;
o harness grava 1 linha em research/trials/A.csv e atualiza
research/trials_global.csv. Orcamento: 15 trials (A-001..A-015).

Grade: snapshots a cada 1 s (pre-registrada, fixa para os 4 horizontes),
pontos com lacuna > 3 s no [t, t+h] removidos (ver sinais_a.mascara_sem_gap).
Sinal: unidades NATURAIS de cada feature (OFI em contratos acumulados em h;
I adimensional; microprice-mid em pts). O harness computa r = sinal*alvo e
liq = r - custo; a leitura em pts por evento (sign(sinal)*alvo no quantil
extremo) vai no relatorio.

Ordem dos 15 trials (pre-registrada antes de rodar):
  A1  ofi1_L1      h=15 custo 2.5 / 7.5                          (2)
  A2  ofi5_L1L5    h=15 custo 2.5 / 7.5                          (2)
  A3  deseq_I      h=15 custo 2.5 / 7.5                          (2)
  A4  micro_mid    h=15 custo 2.5 / 7.5                          (2)
  A5  beta| |dmid| h=15 custo 2.5                                (1)
  A5  ofi1 beta>=p70 h=15 custo 2.5                              (1)
  A2  ofi5|ofi1    h=15 custo 2.5                                (1)
  A3  I|ofi1       h=15 custo 2.5                                (1)
  A4  micro        h=5  custo 2.5                                (1)
  A1  ofi1         h=5  custo 2.5                                (1)
  A1  ofi1         h=30 custo 2.5                                (1)
  ------------------------------------------------------------ 15

Uso (da raiz):
  env -u PYTHONPATH .venv/bin/python research/agentes/A/run_trials.py
"""
import json
import os
import sys

import numpy as np

sys.path.insert(0, 'research')
sys.path.insert(0, 'research/agentes/A')
import cache_loader as C  # noqa: E402
import sinais_a as SA  # noqa: E402
from harness import avaliar as H  # noqa: E402
from harness import baselines as HB  # noqa: E402

SAIDA = os.path.join('research', 'agentes', 'A')
ARQ = os.path.join(SAIDA, 'resultados_a.json')
ARQ_BL = os.path.join(SAIDA, 'baselines_a.json')

CHAVES = ["alvo", "t0", "dia", "ofi1", "ofi5", "I", "micro", "beta"]


def figuras(h):
    return {
        "ofi1": lambda dd, ii: SA.ofi_h(dd, 1, h)[ii],
        "ofi5": lambda dd, ii: SA.ofi_h(dd, 5, h)[ii],
        "I": lambda dd, ii: SA.deseq_top(dd)[ii],
        "micro": lambda dd, ii: SA.microprice_mid(dd)[ii],
        "beta": lambda dd, ii: SA.beta_cks_60(dd)[ii],
    }


def build(dia, h):
    d = C.carrega(dia)
    return SA.eventos(d, figuras(h), h)


def pool(h):
    partes = [build(d, h) for d in C.DIAS]
    return SA.concat_dias(partes, CHAVES)


def parcial(y, x):
    """Residual de y sobre x (com intercepto), bivariado."""
    X = np.column_stack([np.ones(len(x)), x])
    b = np.linalg.lstsq(X, y, rcond=None)[0]
    return y - X @ b


def main():
    assert not os.path.exists(os.path.join('research', 'trials', 'A.csv')), \
        "A.csv ja existe: nao reexecutar (append-only)."
    registros = []
    n = [0]

    def run(hip, nome, h, custo, s, a, d, t0, desc):
        n[0] += 1
        assert n[0] <= 15, "orcamento de 15 trials"
        r = H.avaliar(s, a, h, custo, dias=d, t0=t0, agente="A",
                      hipotese=hip, descricao=desc, gravar=True)
        print(f"A-{n[0]:03d} {hip} {nome} h={h} c={custo} n={r['n_eventos']} "
              f"IC={r['ic_spearman']:.4f} t={r['ic_t']:.2f} p={r['ic_p']:.4f} "
              f"pwild={r['ic_p_wild']} bruto={r['bruto_mean']:.2f} "
              f"liq25={r['liq_passivo_mean']:.2f} liq75={r['liq_ativo_mean']:.2f} "
              f"dias={r['dias_positivos']} p1={r['p1']} p2={r['p2']} "
              f"id={r['ledger_id']}")
        registros.append({
            "hipotese": hip, "nome": nome, "horizonte": h, "custo": custo,
            "ledger_id": r["ledger_id"], "n_eventos": r["n_eventos"],
            "n_dias": r["n_dias"], "dias_positivos": r["dias_positivos"],
            "ic_spearman": r["ic_spearman"], "ic_t": r["ic_t"],
            "ic_p": r["ic_p"], "ic_p_wild": r["ic_p_wild"],
            "bruto_mean": r["bruto_mean"],
            "liq_passivo_mean": r["liq_passivo_mean"],
            "liq_ativo_mean": r["liq_ativo_mean"],
            "p1": r["p1"], "p2": r["p2"], "passou": r["passou"],
            "por_dia": r["por_dia"], "extremo": r["extremo"],
            "quantil_tabela": r["quantil_tabela"],
            "veredito_portoes": r["veredito_portoes"],
        })
        return r

    # ---------------------------------------------------------------- A1
    h = 15
    P = pool(h)
    a, d, t0 = P["alvo"], P["dia"], P["t0"]
    r_a1 = run("A1", "ofi1_L1", h, 2.5, P["ofi1"], a, d, t0,
               "A1 OFI L1 acumulado (t-15,t] h=15 custo=2.5")
    run("A1", "ofi1_L1", h, 7.5, P["ofi1"], a, d, t0,
        "A1 OFI L1 acumulado (t-15,t] h=15 custo=7.5")

    # baselines do trial principal (A1 h=15, custo 2.5) — nao grava ledger
    bl1 = HB.baselines(P["ofi1"], a, d, t0, seed=0)

    # ---------------------------------------------------------------- A2
    run("A2", "ofi5_L1L5", h, 2.5, P["ofi5"], a, d, t0,
        "A2 MLOFI5 (OFI 5 niveis) acumulado h=15 custo=2.5")
    run("A2", "ofi5_L1L5", h, 7.5, P["ofi5"], a, d, t0,
        "A2 MLOFI5 (OFI 5 niveis) acumulado h=15 custo=7.5")

    # ---------------------------------------------------------------- A3
    run("A3", "deseq_I", h, 2.5, P["I"], a, d, t0,
        "A3 desequilibrio I=(Qb-Qa)/(Qb+Qa) topo h=15 custo=2.5")
    run("A3", "deseq_I", h, 7.5, P["I"], a, d, t0,
        "A3 desequilibrio I=(Qb-Qa)/(Qb+Qa) topo h=15 custo=7.5")

    # ---------------------------------------------------------------- A4
    run("A4", "micro_mid", h, 2.5, P["micro"], a, d, t0,
        "A4 microprice-mid h=15 custo=2.5")
    run("A4", "micro_mid", h, 7.5, P["micro"], a, d, t0,
        "A4 microprice-mid h=15 custo=7.5")

    # ---------------------------------------------------------------- A5
    beta = P["beta"]
    okb = np.isfinite(beta) & np.isfinite(a)
    run("A5", "beta_absdmid", h, 2.5, beta[okb], np.abs(a[okb]), d[okb],
        t0[okb], "A5 beta_CKS(60s) vs |dmid| magnitude h=15 custo=2.5")
    q70 = np.quantile(beta[okb], 0.70)
    hi = okb & (beta >= q70)
    run("A5", "ofi1_beta_hi", h, 2.5, P["ofi1"][hi], a[hi], d[hi], t0[hi],
        "A5 OFI L1 h=15 condicionado beta_CKS>=p70 custo=2.5")

    # ------------------------------------------- bivariados e outros h
    run("A2", "ofi5_res_ofi1", h, 2.5, parcial(P["ofi5"], P["ofi1"]), a, d, t0,
        "A2 MLOFI5 residual sobre OFI_L1 h=15 custo=2.5")
    run("A3", "I_res_ofi1", h, 2.5, parcial(P["I"], P["ofi1"]), a, d, t0,
        "A3 I residual sobre OFI_L1 h=15 custo=2.5")

    P5 = pool(5)
    run("A4", "micro_mid_h5", 5, 2.5, P5["micro"], P5["alvo"], P5["dia"],
        P5["t0"], "A4 microprice-mid h=5 custo=2.5")
    run("A1", "ofi1_L1_h5", 5, 2.5, P5["ofi1"], P5["alvo"], P5["dia"],
        P5["t0"], "A1 OFI L1 h=5 custo=2.5")

    P30 = pool(30)
    run("A1", "ofi1_L1_h30", 30, 2.5, P30["ofi1"], P30["alvo"], P30["dia"],
        P30["t0"], "A1 OFI L1 h=30 custo=2.5")

    with open(ARQ, "w") as fh:
        json.dump(registros, fh, indent=1, default=str)
    with open(ARQ_BL, "w") as fh:
        json.dump({"A1_h15": bl1}, fh, indent=1, default=str)
    print("TRIALS:", len(registros))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
