"""Construcao dos eventos do Agente C (C1..C4) em arrays numpy.

Grade de eventos = snapshots amostrados a cada `passo_s` (default 1.0 s) na
janela comum, alternando lado (pedido neutro) para C1/C2; o lado e' dado pelo
sinal contrario para C3/C4.

C1: fill rate da passiva (fila conservadora, 5 s) por quartil de agressao
    (n de ticks em [t0-1s, t0)) e o dm_mid condicional (selecao adversa).
C2: C_SA por quartil de rajada (100 ms e 1 s), quartis no treino LODO,
    alvo C_SA em +1/+5/+30 s.
C3: reversao de desequilibrio extremo (I-0.5, p90 treino) com execucao
    passiva conservadora; sinal CONTRARIO: I alto -> vende no ask.
C4: sensibilidade da execucao a expiracao 2/5/10/15 s (mesmo sinal de C3).

Causalidade: sinal em t0 usa so' dados <= t0 (snapshot); alvo em t+h usa o
primeiro snapshot >= t+h. Fila = topo real; abatida so' por (flags&96) in
(32,64) do lado oposto, last == preco de entrada; cancelamentos saem do fim
(nao abatem a fila a frente) -> simulador CONSERVADOR.
"""
from __future__ import annotations

import numpy as np

from sim_fila import Pregao, simula_fila

HORIZONTES = (5, 15, 30, 60)
P90 = 0.90
RAJADAS = (0.1, 1.0)
HORIZ_SA = (1.0, 5.0, 30.0)
EXPIRACOES = (2.0, 5.0, 10.0, 15.0)
EXPIRA_BASE = 5.0


def amostra(d: Pregao, passo_s=1.0):
    """Snapshots a cada `passo_s` segundos a partir do inicio da janela."""
    idx = []
    t = float(d.bts[0])
    while t <= float(d.bts[-1]):
        i = int(np.searchsorted(d.bts, t))
        if i >= d.n:
            break
        idx.append(i)
        t = float(d.bts[i]) + passo_s
    return np.asarray(idx, dtype=int)


def deseq(d: Pregao, i):
    """I - 0.5 no topo (Qb, Qa nivel 0); NaN se soma<=0."""
    qb = float(d.qb[i, 0]); qa = float(d.qa[i, 0])
    s = qb + qa
    if s <= 0:
        return np.nan
    return qb / s - 0.5


def rajada(d: Pregao, i, w):
    """N de ticks em [t0-w, t0) -- causal (so' passado)."""
    t0 = float(d.bts[i])
    a = int(np.searchsorted(d.ts, t0 - w))
    b = int(np.searchsorted(d.ts, t0))
    return b - a


def mid_fut(d: Pregao, t, h):
    """mid no primeiro snapshot >= t+h; NaN se passa do fim."""
    j = int(np.searchsorted(d.bts, t + h))
    if j >= d.n:
        return np.nan
    return float(d.mid[j])


def eventos_grade(d: Pregao, passo_s=1.0):
    """Eventos neutros para C1/C2: (idx, lado alternado k%2, dias, t0)."""
    idx = amostra(d, passo_s)
    lado = np.where((np.arange(len(idx)) % 2) == 0, 1, -1).astype(np.int8)
    return idx, lado


def eventos_c3(d: Pregao, limiar_p90, passo_s=1.0):
    """Eventos C3: |I-0.5| >= limiar_p90, sinal CONTRARIO.

    Retorna (idx, lado_ordem, forca) -- lado_ordem = -sign(I-0.5): I alto
    (mais bid) -> VENDA (-1); I baixo -> COMPRA (+1).
    """
    idx = amostra(d, passo_s)
    dev = np.array([deseq(d, i) for i in idx])
    ok = np.isfinite(dev) & (np.abs(dev) >= limiar_p90)
    idx = idx[ok]
    dev = dev[ok]
    lado = np.where(dev > 0, -1, 1).astype(np.int8)
    return idx, lado, np.abs(dev)
