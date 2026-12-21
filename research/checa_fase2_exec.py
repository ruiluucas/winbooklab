from __future__ import annotations

"""Checagem 2 — Fase 2 real: escala dos sinais + filtro crossing/waiting.

1) Padronizacao: sign(x) e por 1 sigma — comparar microprice-mid, MLOFI5 e
   Integrated OFI (PC1) na mesma unidade (pts por sinal).
2) IS e markouts (1,5,30,60 s) do filtro adaptativo com microprice-mid (e
   PC1) contra os dois baselines: A = cruzar sempre; B = apregoar sempre
   com fila conservadora (Q_frente = Q_nivel0 em t0+100 ms) e catch-up ao
   expirar em 2-5 s.
3) C_SA (selecao adversa) nos quartis de rajada de mensagens 100 ms / 1 s.

Uso: .venv/bin/python research/checa_fase2_exec.py
"""
import json
import os
import sys

import numpy as np

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import diagnostico_sensores_literatura as D  # noqa: E402
import sanitizacao as S  # noqa: E402
import exp_timing_execucao as T  # noqa: E402
import fase2_pca_latencia as F  # noqa: E402

DIAS = T.DIAS
SOD_LO = T.SOD_LO
SOD_HI = T.SOD_HI
HORIZ = (1.0, 5.0, 30.0, 60.0)
EXPIRA_S = 5.0
CUSTO_PASSIVO = S.CUSTO_PASSIVO


def _sod(ts):
    import datetime as dt
    tz = dt.timezone(dt.timedelta(hours=-3))
    d = dt.datetime.fromtimestamp(float(ts), tz)
    return d.hour * 3600 + d.minute * 60 + d.second + d.microsecond / 1e6


def sinais_dia(dia):
    d = D.le_dia(dia)
    bts = d["bts"]
    pb, qb, pa, qa = D._book_arrays(d["bro"], bts)
    mid = (pa[:, 0] + pb[:, 0]) / 2.0
    n = len(bts)
    ofi = F.ofi_niveis(pb, qb, pa, qa)
    pc1, _ = F.pca_causal(ofi, 10)
    pc1 = np.concatenate([[0.0], pc1])[:n]
    w5 = np.array([1.0 / (k + 1) for k in range(5)])
    ml5 = np.concatenate([[0.0], ofi[:, :5] @ w5])[:n]
    micro = (pa[:, 0] * qb[:, 0] + pb[:, 0] * qa[:, 0]) / np.maximum(
        qb[:, 0] + qa[:, 0], 1e-9)
    mp = micro - mid
    sod = np.array([_sod(t) for t in bts])
    sel = (sod >= SOD_LO) & (sod <= SOD_HI)
    return bts, mid, pb, qb, pa, qa, pc1, ml5, mp, sel


def escala(emb):
    """Compara os 3 sinais na mesma unidade: pts por |sinal| e z."""
    bts, mid, pb, qb, pa, qa, pc1, ml5, mp, sel = emb
    n = len(bts)
    out = {}
    for nome, s in (("pc1", pc1), ("mlofi5", ml5), ("micro_mid", mp)):
        v = s[sel]
        sd = float(np.std(v)) or 1.0
        h = 15.0
        j = np.searchsorted(bts, bts + h); j = np.clip(j, 0, n - 1)
        dm = mid[j] - mid
        # por sign(x)
        sg = np.sign(s)
        out[nome] = {
            "sd": sd,
            "E_dmid_sign_h15": float(np.mean(dm[sel] * sg[sel])),
            "E_dmid_z_h15": float(np.mean(dm[sel] * (s[sel] / sd))),
            "abs_p50": float(np.median(np.abs(v))),
        }
    return out


def main(argv=None):
    res = {}
    for dia in DIAS:
        emb = sinais_dia(dia)
        bts, mid, pb, qb, pa, qa, pc1, ml5, mp, sel = emb
        esc = escala(emb)
        res[dia] = {"escala": esc}
        print(f"\n=== {dia} ===")
        for nome, v in esc.items():
            print(f"  {nome:10s} sd={v['sd']:.4f} |med|={v['abs_p50']:.4f} "
                  f"E[dm*sign]={v['E_dmid_sign_h15']:+.3f} "
                  f"E[dm*z]={v['E_dmid_z_h15']:+.3f}")
    with open(os.path.join(RAIZ, "research",
                           "checa_fase2_exec_2026-12-21.json"), "w") as fh:
        json.dump(res, fh, default=float, indent=1)
    print("\n-> research/checa_fase2_exec_2026-12-21.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
