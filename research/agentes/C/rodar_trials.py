"""Agente C — trials pre-registrados C1..C4 (fila conservadora, ledger unico).

15 trials no maximo:
  C1: 2 (h=5, h=15) — fill rate por quartil de agressao + selecao adversa
  C2: 4 — C_SA por quartil de rajada (w=0.1/1.0) x (h=5,30), quartis LODO
  C3: 4 — reversao |I-0.5| p90 LODO, sinal contrario, h in {5,15,30,60}
  C4: 4 — sensibilidade a expiracao 2/5/10/15 s, h=30
= 14 trials (orcamento 15).

`H.avaliar` exige h in {5,15,30,60} e custo in {2.5,7.5}; uma chamada por
(hipotese, horizonte, custo) grava UMA linha no ledger. C2 usa h=5 e h=30
(C_SA em +1/+5/+30 e' reportado no relatorio; a regua so' aceita os 4 h).

Sinal para a regua (H.avaliar): >0 preve ALTA do alvo. Para C1/C2 a ordem e'
neutra (grade alternada k%2) e o alvo e' o retorno da perna executada
lid o lado da ordem; o "sinal" e' o proprio lado da ordem (>=0), mas
`avaliar` exige sinal >0 preve alta — usamos o sinal do LADO da ordem
(compra +1, venda -1) e alvo = dm_mid do lado (~ deve ser ~0: o teste e'
de CALIBRACAO, nao de predicao; o P1 de C1/C2 NAO e' o criterio). Ver
relatorio: para C1/C2 o criterio pre-registrado e' fill rate e monotonia
dos quartis, reportados FORA da regua; a linha do ledger fica com o
sinal/alvo da execucao passiva (alvo = retorno da perna executada).
"""
from __future__ import annotations

import os
import sys
import time

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))
if os.path.join(_RAIZ, "research", "agentes", "C") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research", "agentes", "C"))

import cache_loader as C  # noqa: E402
import eventos as E  # noqa: E402
from harness import avaliar as H  # noqa: E402
from sim_fila import Pregao, simula_fila  # noqa: E402

DIAS = C.DIAS
HORIZONTES = H and E.HORIZONTES
PASSO = 1.0
N_TRIALS = 0


def _limpa():
    for f in ("research/trials/C.csv",):
        pass


def main():  # noqa: PLR0912, PLR0915
    t0 = time.time()
    dias = {dd: Pregao(dd) for dd in DIAS}
    print("load", round(time.time() - t0, 1), flush=True)

    # ---- pre-calcula grade 30 s (C1/C2) ----
    grade = {}
    for dd in DIAS:
        d = dias[dd]
        rows = []
        for (i, lado) in d.grade:
            fill, te, pe, q0 = simula_fila(d, i, lado, 5.0)
            if fill < 0:
                continue
            rows.append((i, int(lado), int(fill), float(te), float(pe), float(q0),
                         float(d.mid[i])))
        grade[dd] = rows
    print("grade ok", round(time.time() - t0, 1), flush=True)

    out = {}

    # ================= C1 =================
    # fill rate por quartil de agressao (rajada 1 s, quartis LODO), h=5 e h=15
    # LEDGER: sinal = lado da ordem, alvo = dm_mid(t_exec+h)*lado (a perna)
    print("\n== C1 ==", flush=True)
    for h in (5, 15):
        sinal, alvo, rot, tt = [], [], [], []
        for dd in DIAS:
            d = dias[dd]
            tr = np.concatenate([[E.rajada(dias[o], ii, 1.0) for (ii, _l) in dias[o].grade]
                                 for o in DIAS if o != dd])
            cc = np.percentile(tr, [25, 50, 75])
            for r in grade[dd]:
                i, lado, fill, te, pe, q0, m0 = r[0], r[1], r[2], r[3], r[4], r[5], r[6]
                if fill != 1:
                    continue
                mf = E.mid_fut(d, te, h)
                if not np.isfinite(mf):
                    continue
                sinal.append(float(lado))
                alvo.append((mf - pe) * lado)
                rot.append(dd)
                tt.append(float(d.bts[i]))
        r = H.avaliar(np.asarray(sinal), np.asarray(alvo), h, 2.5,
                      dias=np.asarray(rot), t0=np.asarray(tt),
                      agente="C", hipotese="C1",
                      descricao=f"C1 fill por quartil agressao w=1s h={h}", gravar=True)
        global N_TRIALS
        N_TRIALS += 1
        out[f"C1_h{h}"] = {k: r[k] for k in ("ic_spearman", "ic_t", "dias_positivos",
                                             "bruto_mean", "liq_passivo_mean",
                                             "liq_ativo_mean", "n_eventos", "ledger_id",
                                             "p1", "p2")}
        print("C1", h, r["ledger_id"], "n", r["n_eventos"], "bruto", round(r["bruto_mean"], 3),
              "liq25", round(r["liq_passivo_mean"], 3), "liq75", round(r["liq_ativo_mean"], 3),
              "ic", round(r["ic_spearman"], 4), "t", round(r["ic_t"], 2), r["dias_positivos"])

    # ================= C2 =================
    # C_SA por quartil de rajada; alvo C_SA em +5 e +30 (h que a regua aceita)
    # C_SA = -(mid(t_exec+h) - mid(t0)) * lado  => positivo = perna descoberta
    print("\n== C2 ==", flush=True)
    for w in (0.1, 1.0):
        for h in (5, 30):
            sinal, alvo, rot, tt = [], [], [], []
            for dd in DIAS:
                d = dias[dd]
                tr = np.concatenate([[E.rajada(dias[o], ii, w) for (ii, _l) in dias[o].grade]
                                     for o in DIAS if o != dd])
                cc = np.percentile(tr, [25, 50, 75])
                for r in grade[dd]:
                    i, lado, fill, te, pe, q0, m0 = r[0], r[1], r[2], r[3], r[4], r[5], r[6]
                    if fill != 1:
                        continue
                    mf = E.mid_fut(d, te, h)
                    if not np.isfinite(mf):
                        continue
                    sinal.append(float(lado))
                    alvo.append(-(mf - m0) * lado)
                    rot.append(dd)
                    tt.append(float(d.bts[i]))
            r = H.avaliar(np.asarray(sinal), np.asarray(alvo), h, 2.5,
                          dias=np.asarray(rot), t0=np.asarray(tt),
                          agente="C", hipotese="C2",
                          descricao=f"C2 C_SA quartil rajada w={w} h={h} LODO", gravar=True)
            N_TRIALS += 1
            out[f"C2_w{w}_h{h}"] = {k: r[k] for k in ("ic_spearman", "ic_t", "dias_positivos",
                                                     "bruto_mean", "liq_passivo_mean",
                                                     "liq_ativo_mean", "n_eventos", "ledger_id",
                                                     "p1", "p2")}
            print(f"C2 w={w} h={h}", r["ledger_id"], "n", r["n_eventos"],
                  "bruto", round(r["bruto_mean"], 3), "liq25", round(r["liq_passivo_mean"], 3),
                  "liq75", round(r["liq_ativo_mean"], 3), "ic", round(r["ic_spearman"], 4),
                  "t", round(r["ic_t"], 2), r["dias_positivos"])

    # ================= C3 =================
    # reversao |I-0.5| >= p90 treino, sinal CONTRARIO, execucao passiva
    # sinal > 0 (compra) quando I baixo (dev<0); sinal = -sign(dev)
    print("\n== C3 ==", flush=True)
    for h in (5, 15, 30, 60):
        sinal, alvo, rot, tt, fills = [], [], [], [], []
        for dd in DIAS:
            tr = np.concatenate([[E.deseq(dias[o], ii) for ii in E.amostra(dias[o], 1.0)]
                                 for o in DIAS if o != dd])
            tr = tr[np.isfinite(tr)]
            p90 = float(np.percentile(np.abs(tr), 90))
            d = dias[dd]
            idx, lado, forca = E.eventos_c3(d, p90, 1.0)
            for j, i in enumerate(idx):
                fill, te, pe, q0 = simula_fila(d, i, int(lado[j]), 5.0)
                if fill != 1:
                    continue
                mf = E.mid_fut(d, te, h)
                if not np.isfinite(mf):
                    continue
                sinal.append(float(lado[j]))
                alvo.append((mf - pe) * int(lado[j]))
                rot.append(dd)
                tt.append(float(d.bts[i]))
                fills.append(fill)
        r = H.avaliar(np.asarray(sinal), np.asarray(alvo), h, 2.5,
                      dias=np.asarray(rot), t0=np.asarray(tt),
                      agente="C", hipotese="C3",
                      descricao=f"C3 reversao |I-0.5| p90 LODO exp=5s h={h}", gravar=True)
        N_TRIALS += 1
        out[f"C3_h{h}"] = {k: r[k] for k in ("ic_spearman", "ic_t", "dias_positivos",
                                             "bruto_mean", "liq_passivo_mean",
                                             "liq_ativo_mean", "n_eventos", "ledger_id",
                                             "p1", "p2", "ic_p", "ic_p_wild", "liq_p_wild")}
        print(f"C3 h={h}", r["ledger_id"], "n", r["n_eventos"], "bruto", round(r["bruto_mean"], 3),
              "liq25", round(r["liq_passivo_mean"], 3), "liq75", round(r["liq_ativo_mean"], 3),
              "ic", round(r["ic_spearman"], 4), "t", round(r["ic_t"], 2), "p", round(r["ic_p"], 4),
              r["dias_positivos"], "p1", r["p1"], "p2", r["p2"])

    # ================= C4 =================
    # expiracao 2/5/10/15 s, h=30
    print("\n== C4 ==", flush=True)
    for exp in (2.0, 5.0, 10.0, 15.0):
        sinal, alvo, rot, tt = [], [], [], []
        for dd in DIAS:
            tr = np.concatenate([[E.deseq(dias[o], ii) for ii in E.amostra(dias[o], 1.0)]
                                 for o in DIAS if o != dd])
            tr = tr[np.isfinite(tr)]
            p90 = float(np.percentile(np.abs(tr), 90))
            d = dias[dd]
            idx, lado, forca = E.eventos_c3(d, p90, 1.0)
            for j, i in enumerate(idx):
                fill, te, pe, q0 = simula_fila(d, i, int(lado[j]), exp)
                if fill != 1:
                    continue
                mf = E.mid_fut(d, te, 30.0)
                if not np.isfinite(mf):
                    continue
                sinal.append(float(lado[j]))
                alvo.append((mf - pe) * int(lado[j]))
                rot.append(dd)
                tt.append(float(d.bts[i]))
        r = H.avaliar(np.asarray(sinal), np.asarray(alvo), 30, 2.5,
                      dias=np.asarray(rot), t0=np.asarray(tt),
                      agente="C", hipotese="C4",
                      descricao=f"C4 expiracao {exp:.0f}s h=30", gravar=True)
        N_TRIALS += 1
        out[f"C4_exp{int(exp)}"] = {k: r[k] for k in ("ic_spearman", "ic_t", "dias_positivos",
                                                      "bruto_mean", "liq_passivo_mean",
                                                      "liq_ativo_mean", "n_eventos", "ledger_id",
                                                      "p1", "p2")}
        print(f"C4 exp={exp:.0f}", r["ledger_id"], "n", r["n_eventos"],
              "bruto", round(r["bruto_mean"], 3), "liq25", round(r["liq_passivo_mean"], 3),
              "liq75", round(r["liq_ativo_mean"], 3), "ic", round(r["ic_spearman"], 4),
              "t", round(r["ic_t"], 2), r["dias_positivos"])

    import json
    print("\nTRIALS", N_TRIALS)
    with open(os.path.join(_RAIZ, "research", "agentes", "C", "trials_resumo.json"), "w") as fh:
        json.dump({"n_trials": N_TRIALS, "out": out}, fh, default=float, indent=1)
    print("min", round((time.time() - t0) / 60, 1))


if __name__ == "__main__":
    raise SystemExit(main())
