from __future__ import annotations

"""Exemplo minimo de chamada do agente (padrao A-D).

Mostra o contrato esperado pelos agentes: montar `sinal` (n,), `alvo` (n,)
em BRUTO, `dias` (n,) e `t0` (n,), chamar `avaliar(...)` uma vez por
(hipotese, horizonte, custo) e gravar no ledger do agente.

Uso a partir da raiz do repo:
    env -u PYTHONPATH .venv/bin/python research/harness/exemplo_agente.py

NAO grava no ledger (gravar=False); o agente real usa gravar=True com
`agente='A'` e `hipotese='A1'`.
"""

import os
import sys

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))

import cache_loader as C  # noqa: E402
from harness import avaliar as H  # noqa: E402
from harness import baselines as HB  # noqa: E402


def eventos_l1(dia):
    """Eventos no instante t: sinal L1 = desequilibrio do topo; alvo = dmid.

    (Exemplo didatico; o agente substitui pelo seu sinal pre-registrado.)
    """
    d = C.carrega(dia)
    deseq = (d.qb[:, 0] - d.qa[:, 0]) / np.maximum(d.qb[:, 0] + d.qa[:, 0], 1.0)
    return d, deseq


def monta_arrays(dias, h, sub=2000, seed=0):
    """Arrays dos 5 dias: (sinal, alvo, rotulo, t0) em grade de tempo.

    `sub`: eventos por dia (amostragem regular dos snapshots; o agente
    real pode usar todos os eventos ou uma grade de tempo). `h` em s.
    """
    sinal, alvo, rot, t0 = [], [], [], []
    for dd in dias:
        d, s = eventos_l1(dd)
        idx = np.linspace(0, d.n - 1, sub).astype(int)
        j = np.searchsorted(d.bts, d.bts[idx] + h)
        ok = j < d.n
        fut = np.empty(sub)
        fut[ok] = d.mid[j[ok]]
        a = np.where(ok, fut - d.mid[idx], np.nan)
        sinal.append(s[idx])
        alvo.append(a)
        rot.append(np.full(sub, dd))
        t0.append(d.bts[idx])
    return (np.concatenate(sinal), np.concatenate(alvo),
            np.concatenate(rot), np.concatenate(t0))


def main():
    h = 15
    s, a, d, t0 = monta_arrays(C.DIAS, h)
    # P1: uma chamada por (hipotese, horizonte, custo) — o harness grava
    # exatamente 1 linha no ledger do agente por chamada.
    for custo in (2.5, 7.5):
        r = H.avaliar(s, a, h, custo, dias=d, t0=t0, agente="A",
                      hipotese="A1", descricao=f"exemplo deseq L1 h={h}",
                      gravar=False)
        print(f"custo={custo} n={r['n_eventos']} ic={r['ic_spearman']:.4f} "
              f"t={r['ic_t']:.2f} dias={r['dias_positivos']} p1={r['p1']} "
              f"p2={r['p2']} liq25={r['liq_passivo_mean']:.3f}")
    # baselines B0/B1/B2 (P1 exige IC > B1 e nao significativo em B2)
    bl = HB.baselines(s, a, d, t0, seed=0, n_b0=200, n_b2=20)
    print("B0 p95", round(bl["b0"]["p95"], 4), "B1 ic",
          round(bl["b1"]["ic_medio"], 4), "B2 p", round(bl["b2"]["p_valor"], 3),
          "bate_b2", bl["bate_b2"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
