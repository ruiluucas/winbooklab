"""Simulador de fila CONSERVADORA + eventos do Agente C (execucao passiva).

Regras (pre-registro, hypotheses.md -> AGENTE C):
  - Ordem passiva nova no topo real: COMPRA em BID0, VENDA em ASK0, em t0
    (snapshot). Entra atras da fila que ja esta no nivel (Q_frente = qtd do
    topo no instante t0).
  - Cancelamentos saem do FIM da fila e NAO abatem a fila a frente
    (proxy sem L3: nao ha dado de cancelamento no banco).
  - A fila a frente so' e' abatida por tick com (flags&96) IN (32,64) do lado
    OPOSTO e last == p_ent (negocio executado no nivel); Q_frente -= vol.
    Preenche quando Q_frente <= 0 OU o preco atravessa o nivel:
      COMPRA: pb0(t) < p_ent ;  VENDA: pa0(t) > p_ent.
  - Sem crossing, sem catch-up (posicao nao executada e' simplesmente ausente).
  - Expiracao E (5 s pre-registrado; C4 varre 2/5/10/15 s).
  - Nunca cruza lacuna > GAP_ALERTA_S (3 s) entre snapshots/ticks da janela:
    evento descartado (mascara valida).
  - Causalidade estrita: so' dados com ts <= t_exec usados; o sinal em t0 usa
    apenas snapshots <= t0.
"""
from __future__ import annotations

import os
import sys

import numpy as np

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if os.path.join(_RAIZ, "research") not in sys.path:
    sys.path.insert(0, os.path.join(_RAIZ, "research"))

import cache_loader as C  # noqa: E402
import sanitizacao as S  # noqa: E402

GAP_S = S.GAP_ALERTA_S
F_BUY = S.TICK_FLAG_BUY
F_SELL = S.TICK_FLAG_SELL
F_MASK = F_BUY | F_SELL


class Pregao:
    """Um pregao do cache + arrays de simulacao."""

    def __init__(self, dia):
        d = C.carrega(dia)
        self.dia = dia
        self.d = d
        self.bts = d.bts
        self.pb, self.qb = d.pb, d.qb
        self.pa, self.qa = d.pa, d.qa
        self.mid = d.mid
        self.n = d.n
        self.ts = d.ts
        self.last = d.last
        self.vol = d.vol
        f = d.flags
        self.lado = np.where((f & F_MASK) == F_BUY, 1,
                             np.where((f & F_MASK) == F_SELL, -1, 0)).astype(np.int8)
        self.gap_dt = np.diff(self.bts) > GAP_S
        self.t0 = self.bts[0]
        # probabilidade de fill (C1) na grade de 30 s neutra (so reporte)
        self.grade = self._monta_grade()

    def _monta_grade(self):
        out = []
        vistos = set()
        for i in range(self.n):
            b = int((self.bts[i] - self.bts[0]) // 30.0)
            if b in vistos:
                continue
            vistos.add(b)
            if i < self.n - 1 and self.gap_dt[i]:
                continue
            out.append((i, 1 if (len(out) % 2 == 0) else -1))
        return out

    def gap_cruza(self, a, b):
        """True se [a,b] cruza lacuna > GAP_S entre snapshots."""
        j0 = int(np.searchsorted(self.bts, a))
        j1 = int(np.searchsorted(self.bts, b))
        if j1 <= j0:
            return False
        return bool(self.gap_dt[j0:j1].any())


def simula_fila(d, i, lado, expira=5.0):
    """Simula uma ordem passiva no snapshot i (t0 = bts[i]).

    lado +1 COMPRA (BID0), -1 VENDA (ASK0).
    Devolve (fill, t_exec, p_ent, q_frente0) ou fill=0 e t_exec/p_ent qdo
    nao executa (t_exec = t0+expira, p_ent = preco de entrada).
    """
    n = d.n
    t0 = float(d.bts[i])
    p_ent = float(d.pb[i, 0] if lado > 0 else d.pa[i, 0])
    q0 = float(d.qb[i, 0] if lado > 0 else d.qa[i, 0])
    q = q0
    if p_ent <= 0 or q <= 0:
        return 0, t0 + expira, p_ent, q0
    t_fim = t0 + expira
    if d.gap_cruza(t0, t_fim):
        return -1, np.nan, p_ent, q0           # invalido (gap)
    a = int(np.searchsorted(d.ts, t0))
    b = int(np.searchsorted(d.ts, t_fim))
    m_max = len(d.ts)
    for m in range(a, min(b, m_max)):
        # cruzamento do preco (snapshot mais recente <= ts[m])
        j = int(np.searchsorted(d.bts, d.ts[m], side="right")) - 1
        if j < 0:
            j = 0
        if lado > 0 and d.pb[j, 0] < p_ent:
            return 1, float(d.ts[m]), p_ent, q0
        if lado < 0 and d.pa[j, 0] > p_ent:
            return 1, float(d.ts[m]), p_ent, q0
        if d.last[m] == p_ent:
            lm = d.lado[m]
            if (lado > 0 and lm < 0) or (lado < 0 and lm > 0):
                q -= d.vol[m]
                if q <= 0:
                    return 1, float(d.ts[m]), p_ent, q0
    return 0, t_fim, p_ent, q0


def mid_em(d, t, h):
    """mid no primeiro snapshot >= t+h (causal). None se passa do fim."""
    j = int(np.searchsorted(d.bts, t + h))
    if j >= d.n:
        return None
    return float(d.mid[j])


def monta_eventos(d, i, lado, expira=5.0):
    """Registro de uma ordem: o que C1/C2/C3/C4 reportam por evento."""
    fill, t_exec, p_ent, q0 = simula_fila(d, i, lado, expira)
    return {"fill": fill, "t_exec": t_exec, "p_ent": p_ent, "q0": q0,
            "t0": float(d.bts[i]), "lado": lado, "i": int(i)}
