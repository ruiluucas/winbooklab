"""Agente D — executor dos trials D1-D2 (regua unica `harness.avaliar`).

Roda os trials pre-registrados e grava research/trials/D.csv. Ver
`research/agentes/D/relatorio.md` para o desenho.

Uso (da raiz do repo):
    env -u PYTHONPATH .venv/bin/python research/agentes/D/executa_trials.py
"""
from __future__ import annotations

import json
import math
import os
import sys

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))
if os.path.join(_RAIZ, "research", "agentes", "D") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research", "agentes", "D"))

import agente_d as A  # noqa: E402
import cache_loader as C  # noqa: E402
from harness import avaliar as H  # noqa: E402
from harness import baselines as HB  # noqa: E402

H_HORIZONTES = (5, 15, 30, 60)
FILTRO_H = 15
SINAL_BASE = "ofi_l1"      # sinal de A1 (OFI L1 normalizado por profundidade)

# ---------------------------------------------------------------------------
# Montagem por dia (cache em memoria -> 5 dias ~1.5 GB; rodar 1 h por vez)
# ---------------------------------------------------------------------------
def monta_dia(dia, h):
    d = C.carrega(dia)
    ofi = A.ofi_l1_series(d)
    ir = A.irreversibilidade_janela(d)
    alvo = A.alvo_futuro(d, h)
    return {"dia": dia, "d": d, "ofi": ofi, "ir": ir, "alvo": alvo,
            "bts": d.bts}


def monta_all(h):
    """Concatena os 5 dias para um h. Usa todos os snapshots (n ~ 650k)."""
    s, a, dias, t0, ir = [], [], [], [], []
    for dia in C.DIAS:
        m = monta_dia(dia, h)
        s.append(m["ofi"]); a.append(m["alvo"])
        dias.append(np.full(len(m["bts"]), dia))
        t0.append(m["bts"]); ir.append(m["ir"])
    return (np.concatenate(s), np.concatenate(a), np.concatenate(dias),
            np.concatenate(t0), np.concatenate(ir))


def grava(nome, obj):
    p = os.path.join(_RAIZ, "research", "agentes", "D", nome)
    with open(p, "w") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=1, default=float)
    print("->", p, flush=True)


# ---------------------------------------------------------------------------
# Trials
# ---------------------------------------------------------------------------
def rodar():
    """15 trials: D1 (8) + D2 (7).

    D1: filtro de irreversibilidade sobre ofi_l1, h=15, custos 2.5/7.5.
        - base (sem filtro): 2 trials
        - filtro hi (A > mediana do treino LODO): 2 trials
        - filtro lo (A <= mediana do treino LODO): 2 trials
        - delta liq no relatorio (nao e' trial)
        (mais 2 trials de placebo: sinal embaralhado? Nao: orcamento 15.)
    D2: regime CUSUM (alarme) como condicionamento:
        - base com sinal ofi_l1*alarme, h=15, custos 2.5/7.5: 2
        - sinal de regime puro (alarme como +1/-1 pelo sinal do drift
          recente), h=15, custos 2.5/7.5: 2
        - CUSUM sem alarme -> DADOS INSUFICIENTES (registrado)
        - BOCPD: frac alarme > 90%? Nao (0% > 0.5) -> reportar distribuicao
    """
    out = []
    h = FILTRO_H
    s, a, dias, t0, ir = monta_all(h)

    # --- D1 base (sem filtro), 2 trials ---
    for c in (2.5, 7.5):
        r = H.avaliar(s, a, h, c, dias=dias, t0=t0, agente="D",
                      hipotese="D1",
                      descricao=f"D1 base ofi_l1 h={h} custo={c}",
                      gravar=True)
        out.append(("D1_base", c, _res(r)))

    # --- filtro hi/lo: mediana por dia LODO (quantil no treino dos outros 4) ---
    # LODO para a mediana: para cada dia de teste, mediana dos outros 4 dias
    rot = sorted(set(dias.tolist()))
    med_lodo = np.empty(len(s))
    for k in rot:
        te = dias == k
        tr = dias != k
        v = ir[tr]
        med_lodo[te] = float(np.median(v[np.isfinite(v)]))
    hi = ir > med_lodo
    lo = ~hi

    for nome, mask in (("D1_hi", hi), ("D1_lo", lo)):
        for c in (2.5, 7.5):
            r = H.avaliar(np.where(mask, s, 0.0), a, h, c, dias=dias,
                          t0=t0, agente="D", hipotese="D1",
                          descricao=f"D1 {nome} ofi_l1 h={h} custo={c}",
                          gravar=True)
            out.append((nome, c, _res(r)))

    # --- D2: CUSUM alarme como regime ---
    # O alarme e' causal e por dia (serie de 1 s); condiciona ofi_l1.
    alarme = np.zeros(len(s), dtype=bool)
    for dia in C.DIAS:
        m = dias == dia
        d = C.carrega(dia)
        al, _, _ = A.cusum_serie(d)
        alarme[m] = al[:m.sum()]
    s_al = np.where(alarme, s, 0.0)
    for c in (2.5, 7.5):
        r = H.avaliar(s_al, a, h, c, dias=dias, t0=t0, agente="D",
                      hipotese="D2",
                      descricao=f"D2 ofi_l1 x alarme CUSUM h={h} custo={c}",
                      gravar=True)
        out.append(("D2_alarme", c, _res(r)))

    # regime puro: direcao do drift recente no alarme (-1/+1)
    s_reg = np.zeros(len(s))
    for dia in C.DIAS:
        m = dias == dia
        d = C.carrega(dia)
        bts = d.bts
        j = np.searchsorted(bts, bts - 30.0)
        j = np.clip(j, 0, len(bts) - 1)
        drift = d.mid - d.mid[j]
        al, _, _ = A.cusum_serie(d)
        s_reg[m] = np.where(al & (drift != 0), np.sign(drift), 0.0)
    for c in (2.5, 7.5):
        r = H.avaliar(s_reg, a, h, c, dias=dias, t0=t0, agente="D",
                      hipotese="D2",
                      descricao=f"D2 regime alarme (drift 30s) h={h} custo={c}",
                      gravar=True)
        out.append(("D2_regime", c, _res(r)))

    # --- D1: contraste sem filtro vs filtro no MESMO sinal, h=15 (ja feito
    #     base+hi). Adiciona o filtro hi em h=30 e h=60 (2 trials: o
    #     horizonte de D1 e' o mesmo de A1/A2; h=15 e' o pre-registrado).
    for hh in (30,):
        s3, a3, dias3, t03, ir3 = monta_all(hh)
        rot3 = sorted(set(dias3.tolist()))
        med3 = np.empty(len(s3))
        for k in rot3:
            te = dias3 == k
            tr = dias3 != k
            v = ir3[tr]
            med3[te] = float(np.median(v[np.isfinite(v)]))
        for nome, mask in (("D1_base_h30", np.ones(len(s3), bool)),
                           ("D1_hi_h30", ir3 > med3)):
            for c in (2.5, 7.5):
                r = H.avaliar(np.where(mask, s3, 0.0), a3, hh, c, dias=dias3,
                              t0=t03, agente="D", hipotese="D1",
                              descricao=f"{nome} ofi_l1 h={hh} custo={c}",
                              gravar=True)
                out.append((nome, c, _res(r)))

    grava("trials_resumo.json", [{"nome": n, "custo": c, **r}
                                 for n, c, r in out])
    return out


def _res(r):
    return {
        "n_eventos": r["n_eventos"], "n_dias": r["n_dias"],
        "dias_positivos": r["dias_positivos"],
        "ic_spearman": r["ic_spearman"], "ic_t": r["ic_t"],
        "ic_p": r["ic_p"], "ic_p_wild": r["ic_p_wild"],
        "bruto_mean": r["bruto_mean"],
        "liq_passivo_mean": r["liq_passivo_mean"],
        "liq_ativo_mean": r["liq_ativo_mean"],
        "liq_t": r["liq_t"], "liq_p_wild": r["liq_p_wild"],
        "p1": r["p1"], "p2": r["p2"], "passou": r["passou"],
        "lds": r["lds"], "ledger_id": r["ledger_id"],
        "por_dia": r["por_dia"], "extremo": r["extremo"],
        "veredito_portoes": r["veredito_portoes"],
        "aviso": r["aviso"],
    }


def main():
    rodar()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
