from __future__ import annotations

import argparse
import datetime
import os
import statistics
import sys
from dataclasses import dataclass, field

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.filtros_kalman import (  # noqa: E402
    KalmanBeta, KalmanDesvioMicroprice,
)
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

CUSTO = float(CUSTO_SEM_SPREAD)

@dataclass(frozen=True)
class ParametrosFluxo:
    tolerancia_nivel: float = 25.0
    aceitacao_pts: float = 15.0
    ema_meia_vida_s: float = 25.0
    inclinacao_janela_s: float = 20.0
    janela_instantanea_s: float = 2.0
    ofi_min: float = 1.0
    kalman_barra_contratos: float = 500.0
    kalman_Q: float = 1e-5
    kalman_R: float = 0.05
    z_absorcao: float = -2.0
    z_iniciativa: float = 2.0
    razao_parede_min: float = 1.5
    alvo_pts: float = 150.0
    stop_pts: float = 75.0
    horizonte_s: int = 900
    cooldown_s: float = 180.0
    cooldown_faixa: float = 35.0
    usar_camada1: bool = True
    usar_camada2: bool = True
    usar_camada3: bool = True

@dataclass
class _Estado:
    kalman_beta: KalmanBeta = field(default_factory=KalmanBeta)
    kalman_micro: KalmanDesvioMicroprice = field(default_factory=KalmanDesvioMicroprice)
    vol_barra: float = 0.0
    preco_inicio_barra: float | None = None
    ofi_barra: float = 0.0
    z_atual: float = 0.0
    micro_filtrado: float | None = None
    micro_hist: list = field(default_factory=list)

def alimenta_kalman(est: _Estado, ts, mid: float, micro: float,
                    ofi_1s: float, volume: float,
                    pars: ParametrosFluxo) -> None:
    if est.preco_inicio_barra is None:
        est.preco_inicio_barra = mid
    est.vol_barra += abs(volume)
    est.ofi_barra += ofi_1s

    d = est.kalman_micro.passo(micro - mid)
    est.micro_filtrado = mid + d["desvio"]
    est.micro_hist.append((ts, est.micro_filtrado))

    if est.vol_barra >= pars.kalman_barra_contratos:
        delta_p = mid - est.preco_inicio_barra
        r = est.kalman_beta.passo(delta_p, est.ofi_barra)
        est.z_atual = float(r["z"])
        est.vol_barra = 0.0
        est.preco_inicio_barra = mid
        est.ofi_barra = 0.0

def razao_parede(s, i: int, direcao: int) -> float:
    qb = float(s["qbid0"].iloc[i])
    qa = float(s["qask0"].iloc[i])
    defendida, oposta = (qb, qa) if direcao > 0 else (qa, qb)
    if oposta <= 0:
        return float("inf") if defendida > 0 else 0.0
    return defendida / oposta

def ema_ha_hist(hist: list, ts, segundos: float) -> float | None:
    alvo = ts - datetime.timedelta(seconds=segundos) if hasattr(ts, "tzinfo") \
        else ts - segundos
    for t, v in reversed(hist):
        if t <= alvo:
            return v
    return None

def niveis_estruturais(poc: float, vah: float, val: float,
                       fech_d1: float | None) -> list[float]:
    out = []
    for v in (poc, vah, val, fech_d1):
        if v is not None and np.isfinite(v):
            out.append(float(v))
    return out

def perto_de_nivel(mid: float, niveis: list[float],
                   tol: float) -> float | None:
    if not niveis:
        return None
    melhor = min(niveis, key=lambda n: abs(mid - n))
    return melhor if abs(mid - melhor) <= tol else None

def executa(s, i0: int, direcao: int, alvo: float, stop: float,
            horizonte: int) -> tuple[dict, int]:
    ts = s.index
    i_fim = int(ts.searchsorted(ts[i0] + datetime.timedelta(seconds=horizonte),
                                side="right"))
    p0 = float(s["mid"].iloc[i0])
    if i_fim <= i0:
        return ({"bruto": 0.0, "motivo": "tempo", "mfe": 0.0, "mae": 0.0}, i0)
    mov = (s["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    mfe, mae = float(mov.max()), float(mov.min())
    ia = np.flatnonzero(mov >= alvo)
    iss = np.flatnonzero(mov <= -stop)
    ka = int(ia[0]) if len(ia) else None
    ks = int(iss[0]) if len(iss) else None
    if ka is not None and (ks is None or ka < ks):
        return ({"bruto": float(alvo), "motivo": "alvo", "mfe": mfe,
                 "mae": mae}, i0 + ka)
    if ks is not None:
        return ({"bruto": float(-stop), "motivo": "stop", "mfe": mfe,
                 "mae": mae}, i0 + ks)
    return ({"bruto": float(mov[-1]), "motivo": "tempo", "mfe": mfe,
             "mae": mae}, i_fim - 1)

def principal() -> int:  # noqa: PLR0912, PLR0915
    ap = argparse.ArgumentParser(
        description="Fluxo+VP: 4 camadas causais sobre um pregão.")
    ap.add_argument("--data", default="2026-12-08")
    ap.add_argument("--fech-d1", type=float, default=None,
                    help="fechamento D-1; se omitido, lê de sessao_ref")
    a = ap.parse_args()

    pars = ParametrosFluxo()
    cur = M.conecta().cursor()
    print(f"carregando {a.data}…", flush=True)
    ticks = M.carrega_ticks(cur, a.data)
    book = M.carrega_book(cur, a.data)
    if ticks.empty:
        raise SystemExit(f"sem ticks para {a.data}")
    s = M.monta_sensores(ticks, M.pivot_book(book))
    print(f"  sensores {len(s):,} | custo {CUSTO:.2f} pts/op", flush=True)

    fech = a.fech_d1
    if fech is None:
        cur.execute("""select fechamento_anterior from sessao_ref
                       where symbol=%s and chave_dia=%s::date""",
                    (M.SIMB, a.data))
        r = cur.fetchone()
        fech = float(r[0]) if r and r[0] else None
    print(f"  fechamento D-1: {fech}", flush=True)

    print("  POC progressivo…", flush=True)
    poc_t, vah_t, val_t = M.estruturas_progressivas(ticks)
    ts_t = pd.DatetimeIndex(ticks["ts"])
    pos = np.clip(ts_t.searchsorted(pd.DatetimeIndex(s.index),
                                    side="right") - 1, 0, len(ticks) - 1)
    poc = poc_t.to_numpy()[pos]
    vah = vah_t.to_numpy()[pos]
    val = val_t.to_numpy()[pos]

    print("  percorrendo o dia…", flush=True)
    est = _Estado()
    trades: list[dict] = []
    ocupado: int | None = None
    ultimo: list = []

    ofi = s["ofi_norm"].to_numpy()
    mid = s["mid"].to_numpy()
    vol = s["agr_2s"].to_numpy()

    for i in range(6, len(s)):
        if not (np.isfinite(mid[i]) and np.isfinite(ofi[i])):
            continue
        alimenta_kalman(est, s.index[i], mid[i], float(s["mid"].iloc[i]),
                        float(ofi[i]), float(vol[i]), pars)

        if ocupado is not None and i <= ocupado:
            continue
        if len(est.micro_hist) < 30:
            continue

        micro = est.micro_filtrado
        if micro is None:
            continue
        micro_antes = ema_ha_hist(est.micro_hist, s.index[i],
                                  pars.inclinacao_janela_s)
        if micro_antes is None:
            continue
        inclinacao = micro - micro_antes
        vwap_i = float(s["vwap"].iloc[i]) if np.isfinite(s["vwap"].iloc[i]) \
            else None

        niveis = niveis_estruturais(float(poc[i]), float(vah[i]),
                                    float(val[i]), fech)
        nivel = perto_de_nivel(mid[i], niveis, pars.tolerancia_nivel)

        for direcao in (1, -1):
            modo = None
            if pars.usar_camada1:
                if nivel is not None:
                    modo = "reversao"
                else:
                    if direcao > 0 and np.isfinite(vah[i]) \
                            and mid[i] >= vah[i] + pars.aceitacao_pts:
                        modo = "continuacao"
                    elif direcao < 0 and np.isfinite(val[i]) \
                            and mid[i] <= val[i] - pars.aceitacao_pts:
                        modo = "continuacao"
                if modo is None:
                    continue

            if pars.usar_camada2:
                if direcao > 0 and inclinacao < 0 and micro < mid[i]:
                    continue
                if direcao < 0 and inclinacao > 0 and micro > mid[i]:
                    continue
                if direcao > 0 and ofi[i] <= 0:
                    continue
                if direcao < 0 and ofi[i] >= 0:
                    continue

            if pars.usar_camada3:
                razao = razao_parede(s, i, direcao)
                if modo == "reversao":
                    if razao < pars.razao_parede_min:
                        continue
                else:
                    if est.z_atual < pars.z_iniciativa:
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

            r, i_sai = executa(s, i, direcao, pars.alvo_pts, pars.stop_pts,
                               pars.horizonte_s)
            trades.append({**r, "direcao": direcao, "ts": s.index[i],
                           "modo": modo, "nivel": nivel,
                           "z_kalman": est.z_atual})
            ocupado = i_sai
            ultimo.append((s.index[i], mid[i]))
            ultimo = [u for u in ultimo
                      if (s.index[i] - u[0]).total_seconds() <= pars.cooldown_s]
            break

    print()
    if not trades:
        print("NENHUM TRADE — as camadas barraram tudo.")
        return 0
    br = [t["bruto"] for t in trades]
    liq = [x - CUSTO for x in br]
    print("=" * 74)
    print(f"FLUXO+VP  {a.data}   n={len(trades)}   custo {CUSTO:.2f}")
    print("=" * 74)
    print(f"  acerto      : {100 * sum(1 for x in liq if x > 0) / len(liq):5.1f}%")
    print(f"  bruto/op    : {statistics.fmean(br):+7.2f}")
    print(f"  líquido/op  : {statistics.fmean(liq):+7.2f}")
    print(f"  total       : {sum(liq):+9.1f}")
    print(f"  mfe mediano : {statistics.median(t['mfe'] for t in trades):+7.1f}")
    print(f"  mae mediano : {statistics.median(t['mae'] for t in trades):+7.1f}")
    for modo in ("reversao", "continuacao"):
        sub = [t for t in trades if t["modo"] == modo]
        if not sub:
            print(f"  {modo:12s}: n=0")
            continue
        sl = [t["bruto"] - CUSTO for t in sub]
        print(f"  {modo:12s}: n={len(sub):3d}  líquido/op "
              f"{statistics.fmean(sl):+7.2f}  acerto "
              f"{100 * sum(1 for x in sl if x > 0) / len(sl):5.1f}%")
    print("=" * 74)
    return 0

if __name__ == "__main__":
    raise SystemExit(principal())
