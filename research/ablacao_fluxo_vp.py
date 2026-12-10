from __future__ import annotations

import argparse
import itertools
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import fluxo_vp as F  # noqa: E402
import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

CUSTO = float(CUSTO_SEM_SPREAD)

def roda_um(s, poc, vah, val, fech, pars):  # noqa: PLR0912, PLR0915
    est = F._Estado()
    trades = []
    ocupado = None
    ultimo: list = []
    ofi = s["ofi_norm"].to_numpy()
    mid = s["mid"].to_numpy()
    vol = s["agr_2s"].to_numpy()

    for i in range(6, len(s)):
        if not (np.isfinite(mid[i]) and np.isfinite(ofi[i])):
            continue
        F.alimenta_kalman(est, s.index[i], mid[i], float(mid[i]),
                          float(ofi[i]), float(vol[i]), pars)
        if ocupado is not None and i <= ocupado:
            continue
        if len(est.micro_hist) < 30:
            continue
        micro = est.micro_filtrado
        if micro is None:
            continue
        antes = F.ema_ha_hist(est.micro_hist, s.index[i],
                              pars.inclinacao_janela_s)
        if antes is None:
            continue
        incl = micro - antes
        niveis = F.niveis_estruturais(float(poc[i]), float(vah[i]),
                                      float(val[i]), fech)
        nivel = F.perto_de_nivel(mid[i], niveis, pars.tolerancia_nivel)

        for direcao in (1, -1):
            modo = None
            if pars.usar_camada1:
                if nivel is not None:
                    modo = "reversao"
                elif direcao > 0 and np.isfinite(vah[i]) \
                        and mid[i] >= vah[i] + pars.aceitacao_pts:
                    modo = "continuacao"
                elif direcao < 0 and np.isfinite(val[i]) \
                        and mid[i] <= val[i] - pars.aceitacao_pts:
                    modo = "continuacao"
                if modo is None:
                    continue
            else:
                modo = "sem_estrutura"

            if pars.usar_camada2:
                if direcao > 0 and incl < 0 and micro < mid[i]:
                    continue
                if direcao < 0 and incl > 0 and micro > mid[i]:
                    continue
                if direcao > 0 and ofi[i] <= 0:
                    continue
                if direcao < 0 and ofi[i] >= 0:
                    continue

            if pars.usar_camada3 and modo != "sem_estrutura":
                razao = F.razao_parede(s, i, direcao)
                if modo == "reversao":
                    if razao < pars.razao_parede_min:
                        continue
                elif modo == "continuacao" and est.z_atual < pars.z_iniciativa:
                    continue

            bloqueado = False
            for t0, p0 in ultimo:
                if (s.index[i] - t0).total_seconds() > pars.cooldown_s:
                    continue
                if abs(mid[i] - p0) <= pars.cooldown_faixa:
                    bloqueado = True
                    break
            if bloqueado:
                continue

            r, i_sai = F.executa(s, i, direcao, pars.alvo_pts, pars.stop_pts,
                                 pars.horizonte_s)
            trades.append({**r, "direcao": direcao, "modo": modo,
                           "z": est.z_atual})
            ocupado = i_sai
            ultimo.append((s.index[i], mid[i]))
            ultimo = [u for u in ultimo
                      if (s.index[i] - u[0]).total_seconds() <= pars.cooldown_s]
            break
    return trades

def metr(tr):
    if not tr:
        return {"n": 0, "liq": 0.0, "acerto": 0.0, "total": 0.0}
    br = [t["bruto"] for t in tr]
    liq = [x - CUSTO for x in br]
    return {"n": len(br), "liq": statistics.fmean(liq),
            "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq),
            "total": sum(liq)}

def principal() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="2026-12-08")
    ap.add_argument("--fech-d1", type=float, default=168100.0)
    a = ap.parse_args()

    cur = M.conecta().cursor()
    print(f"carregando {a.data}…", flush=True)
    ticks = M.carrega_ticks(cur, a.data)
    s = M.monta_sensores(ticks, M.pivot_book(M.carrega_book(cur, a.data)))
    poc_t, vah_t, val_t = M.estruturas_progressivas(ticks)
    ts_t = pd.DatetimeIndex(ticks["ts"])
    pos = np.clip(ts_t.searchsorted(pd.DatetimeIndex(s.index),
                                    side="right") - 1, 0, len(ticks) - 1)
    poc, vah, val = (poc_t.to_numpy()[pos], vah_t.to_numpy()[pos],
                     val_t.to_numpy()[pos])
    print(f"  sensores {len(s):,} | fech D-1 {a.fech_d1}", flush=True)

    base = F.ParametrosFluxo()
    print()
    print(f"{'camadas':12s} {'n':>4s} {'acerto':>7s} {'líq/op':>8s} {'total':>9s}")
    print("-" * 48)
    melhor = None
    totais: dict = {}
    for c1, c2, c3 in itertools.product((False, True), repeat=3):
        pars = F.ParametrosFluxo(usar_camada1=c1, usar_camada2=c2,
                                 usar_camada3=c3, alvo_pts=base.alvo_pts,
                                 stop_pts=base.stop_pts,
                                 horizonte_s=base.horizonte_s)
        tr = roda_um(s, poc, vah, val, a.fech_d1, pars)
        m = metr(tr)
        nome = "".join("1" if x else "-" for x in (c1, c2, c3))
        print(f"{nome:12s} {m['n']:4d} {m['acerto']:6.1f}% {m['liq']:+8.2f}"
              f" {m['total']:+9.1f}")
        if melhor is None or m["total"] > melhor[1]:
            melhor = (nome, m["total"], m["liq"], m["n"])
        totais[nome] = m["total"]

    print()
    print(f"MELHOR ENTRE AS COM ESTRUTURA: ", end="")
    validas = [(k, v) for k, v in totais.items() if k[0] == "1"]
    validas.sort(key=lambda kv: kv[1], reverse=True)
    k, v = validas[0]
    print(f"camadas={k}  total {v:+.1f}")
    print(f"GATILHO CRU (sem camada nenhuma): {totais['---']:+.1f}  ← não é "
          f"estratégia, é a agressão de 30 s sem filtro")
    print()
    print("Digito = camada ligada; '-' = desligada. Ordem: 1 estrutura, "
          "2 direção, 3 Kalman/parede.")
    print("Nota: '-11' == '-1-' porque c3 só age em modo classificado, e sem")
    print("c1 nenhum modo é classificado. Dependência declarada, não bug.")
    print()
    print("REFERÊNCIA: A9 em 08/12 deu -866,4 total (-13,33/op, n=65).")
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())
