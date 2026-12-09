"""QUEBRADO POR DECISÃO (09/12/2026) — não roda mais.

    `winbookcore.dominio.filtros_kalman` foi removido por não ter consumidor de
    produção. Este script importa `KalmanBeta`/`KalmanNivel` dele e agora
    levanta `ImportError` na linha do import.

    O resultado que ele produziu está preservado em
    `docs/estrategia/ESTADO.md`: R² = 3e-5, IM 0,0017 nats — 30× abaixo do
    necessário. A implementação está em `git show 0e801fb`.

    Se for reabrir a família, restaure o módulo daquele commit em vez de
    reescrever o filtro do zero.

O resíduo do Kalman prediz? (09/12/2026)

A PERGUNTA, DEPOIS DO VEREDITO DO GATILHO

    `research/edge_gatilho_cru.py` mostrou que o gatilho de agressão de 30 s
    dá percentil 64 contra o acaso — não carrega informação sobre os próximos
    15 min. Todas as camadas construídas sobre ele herdaram o defeito.

    O `KalmanBeta` está pronto e OCIOSO desde `0e801fb`. Ele estima

        ΔP_t = beta_t * OFI_t + e_t

    e expõe o resíduo NORMALIZADO z_t. Se z mede absorção/iniciativa de
    verdade, então z DEVE predizer o movimento seguinte — e o movimento
    seguinte é o que o trade precisa.

    Este script mede isso DIRETO, sem constituir uma estratégia:

        1  informação mútua / correlação entre z_t e o retorno futuro
        2  retorno médio condicionado a faixas de z
        3  a mesma estatística para o sinal de comparação (OFI cru)

    Se z tiver poder preditivo onde o OFI não tem, há uma fonte de sinal novo
    e vale construir em cima dela. Se não, o problema é o dado, e eu paro.

O QUE ESTE SCRIPT NÃO FAZ

    Não monta estratégia, não escolhe limiar, não otimiza. Medir poder
    preditivo é ANTES de escolher regra — escolher a regra primeiro e medir o
    resultado depois é como uma estratégia nasce sobreajustada.

CAUSALIDADE

    z_t é calculado com dado até t. O retorno futuro é de t até t+H, com
    H em 60, 300 e 900 s. O alinhamento é estrito (`t+H > t`), nunca
    `t >= t+H`.
"""
from __future__ import annotations

import datetime
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.filtros_kalman import KalmanBeta  # noqa: E402

#: barra de volume para o Kalman (contratos). 500 = ~1 barra por 10-60 s.
BARRA_CONTRATOS = 500.0
Q = 1e-5
R = 0.05

HORIZONTES = (60, 300, 900)


def serie_z(ticks, s) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Roda o KalmanBeta sobre o dia. Devolve (ts, z, ofi) na grade de `s`.

    A barra fecha por VOLUME acumulado, não por relógio: às 9:30 um fluxo de
    500 contratos move muito mais que às 15:00, então a barra de volume
    normaliza o "tamanho do passo".

    Causal: `z` da barra é emitido quando a barra FECHA; usamos o valor de
    z que está disponível em `s.index[i]`, carregado para frente por ffill.
    """
    k = KalmanBeta(Q=Q, R=R)
    ofi = s["ofi_norm"].to_numpy()
    mid = s["mid"].to_numpy()
    vol = s["agr_2s"].to_numpy()

    # acumula barras de volume
    ts_fech = []          # instante em que a barra fechou
    z_fech = []
    ofi_fech = []

    vol_barra = 0.0
    p_ini = None
    ofi_barra = 0.0
    for i in range(len(s)):
        if not (np.isfinite(mid[i]) and np.isfinite(ofi[i])):
            continue
        if p_ini is None:
            p_ini = mid[i]
        v = vol[i] if np.isfinite(vol[i]) else 0.0
        vol_barra += abs(v)
        ofi_barra += float(ofi[i])
        if vol_barra >= BARRA_CONTRATOS:
            r = k.passo(mid[i] - p_ini, ofi_barra)
            ts_fech.append(s.index[i])
            z_fech.append(float(r["z"]))
            ofi_fech.append(ofi_barra)
            vol_barra = 0.0
            p_ini = mid[i]
            ofi_barra = 0.0

    return (np.array(ts_fech, dtype="datetime64[ns]"), np.array(z_fech),
            np.array(ofi_fech))


def retorno_futuro(s, ts_grade_ns, horizonte_s: int) -> np.ndarray:
    """Retorno do mid de t até t+H. NaN quando não há H segundos à frente."""
    mid = s["mid"].to_numpy()
    idx = s.index
    out = np.full(len(mid), np.nan)
    dt = datetime.timedelta(seconds=horizonte_s)
    for i in range(len(mid)):
        j = int(idx.searchsorted(idx[i] + dt, side="right"))
        if j >= len(mid):
            continue
        out[i] = mid[j] - mid[i]
    return out


def classe_por_pontos(v: np.ndarray, pontos: int) -> np.ndarray:
    """Discretiza em `pontos` faixas por quantil (só onde não é NaN)."""
    fin = np.isfinite(v)
    out = np.full(len(v), -1, dtype=int)
    if fin.sum() < pontos * 3:
        return out
    cortes = np.nanquantile(v[fin], np.linspace(0, 1, pontos + 1)[1:-1])
    out[fin] = np.searchsorted(cortes, v[fin])
    return out


def info_mutua(x: np.ndarray, y: np.ndarray, nx: int, ny: int) -> float:
    """Informação mútua em NATS entre duas variáveis discretizadas."""
    ok = (x >= 0) & (y >= 0)
    x, y = x[ok], y[ok]
    if len(x) < 10:
        return float("nan")
    pxy = np.zeros((nx, ny))
    for a, b in zip(x, y):
        pxy[a, b] += 1.0
    pxy /= len(x)
    px = pxy.sum(axis=1, keepdims=True)
    py = pxy.sum(axis=0, keepdims=True)
    with np.errstate(divide="ignore", invalid="ignore"):
        termo = pxy * np.log(pxy / (px * py))
    return float(np.nansum(termo))


def principal() -> int:
    cur = M.conecta().cursor()
    dia = "2026-12-08"
    print(f"carregando {dia}…", flush=True)
    ticks = M.carrega_ticks(cur, dia)
    s = M.monta_sensores(ticks, M.pivot_book(M.carrega_book(cur, dia)))
    print(f"  sensores {len(s):,}", flush=True)

    print("  Kalman do impacto do OFI…", flush=True)
    ts_fech, z_fech, ofi_fech = serie_z(ticks, s)
    print(f"  barras de {BARRA_CONTRATOS:.0f} contratos: {len(z_fech):,}",
          flush=True)

    # alinha z ao índice de `s`: z vigente em cada segundo (ffill)
    ts_ns = np.array(s.index.values, dtype="datetime64[ns]")
    pos = np.searchsorted(ts_fech, ts_ns, side="right") - 1
    z_grade = np.where(pos >= 0, z_fech[np.clip(pos, 0, len(z_fech) - 1)], np.nan)
    ofi_grade = np.where(pos >= 0,
                         ofi_fech[np.clip(pos, 0, len(ofi_fech) - 1)], np.nan)
    ofi_cru = s["ofi_norm"].to_numpy()

    print()
    print("=" * 88)
    print("PODER PREDITIVO — 08/12")
    print("=" * 88)
    print("  z_kalman      = residuo normalizado do KalmanBeta (absorcao)")
    print("  ofi_cru       = ofi_norm_1s (o sensor que a A9 usa)")
    print("  Barra: z alto = preco andou MAIS que o beta previa (iniciativa)")
    print("         z baixo = preco andou MENOS (absorcao)")
    print()

    for H in HORIZONTES:
        ret = retorno_futuro(s, ts_ns, H)
        print(f"--- horizonte {H} s ---")
        print(f"{'sensor':14s} {'IM(nats)':>10s} {'corr':>8s}"
              f" {'ret p1':>9s} {'ret p50':>9s} {'ret p99':>9s}")
        for nome, v in (("z_kalman", z_grade), ("ofi_cru", ofi_cru)):
            ok = np.isfinite(v) & np.isfinite(ret)
            if ok.sum() < 100:
                print(f"{nome:14s}  amostra insuficiente ({ok.sum()})")
                continue
            cv = classe_por_pontos(v[ok], 10)
            cr = classe_por_pontos(ret[ok], 10)
            im = info_mutua(cv, cr, 10, 10)
            corr = float(np.corrcoef(v[ok], ret[ok])[0, 1])
            q = np.nanquantile(ret[ok], [0.01, 0.5, 0.99])
            print(f"{nome:14s} {im:10.5f} {corr:+8.4f}"
                  f" {q[0]:+9.1f} {q[1]:+9.1f} {q[2]:+9.1f}")
        print()

    print("=" * 88)
    print("COMO LER")
    print("  Viés de amostra finita da IM com MLE e 10x10 classes:")
    print(f"    (10-1)*(10-1)/(2*n) = {9 * 9 / (2 * 227000):.6f} nats para n~227k.")
    print("  IM acima disso E' associacao estatistica — mas MAGNITUDE importa")
    print("  mais que significancia: IM de 0,0017 nats explica ~1e-3 da")
    print("  informação do retorno, e corr de 0,005 explica 0,003% da")
    print("  variância. Para pagar 5,06 pts de custo num retorno com desvio")
    print("  de ~200 pts seria preciso corr de ~0,16 — 30x maior.")
    print("  corr é linear e subestima relação não-linear; a IM cobre isso.")
    print("=" * 88)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
