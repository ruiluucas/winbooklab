from __future__ import annotations

import collections
import datetime as dt
import os
import sys
import threading
from types import SimpleNamespace

import pytest

CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(CORE, "python"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.mercado import Tick  # noqa: E402

SIMB = "WINZ26"

class Espiao:

    def __init__(self, real, nome, balde):
        self._real, self._nome, self._balde = real, nome, balde

    def __enter__(self):
        self._real.acquire()
        self._balde.append(self._nome)
        return self

    def __exit__(self, *a):
        self._real.release()
        return False

    def acquire(self, *a, **k):
        self._real.acquire(*a, **k)
        self._balde.append(self._nome)
        return True

    def release(self):
        return self._real.release()

def _app_para_snapshot(estado, sessao):
    from winbookcore.infra.wiring import Aplicacao

    app = Aplicacao.__new__(Aplicacao)
    app._ciclos_ms = collections.deque(maxlen=300)
    app._lock_ciclos = threading.Lock()
    app.estado = estado
    app.sessao = sessao
    app.ponta = None
    app.gravador = None
    app.watchdog = None
    app.guardiao = None
    app.coletar = SimpleNamespace(vol_agressivo_recente=lambda: {})
    app.config = SimpleNamespace()
    app._ciclo_ms = 0.0
    app._ciclos = 0
    return app

def _sequencia_coleta(estado, sessao) -> list[str]:
    seq: list[str] = []
    e_orig, f_orig = estado.lock, sessao._lock_fita
    estado.lock = Espiao(e_orig, "estado", seq)
    sessao._lock_fita = Espiao(f_orig, "fita", seq)
    try:
        aplica = ColetarSnapshot(estado, sessao)
        tick = Tick(ts=dt.datetime.now(dt.timezone.utc), symbol=SIMB,
                    time_msc=1, bid=172_000.0, ask=172_005.0, last=172_005.0,
                    volume=2, lado=1, t_recv_ns=1)
        aplica.aplicar_tick(tick)
    finally:
        estado.lock, sessao._lock_fita = e_orig, f_orig
    return seq

def _sequencia_ws(estado, sessao) -> list[str]:
    seq: list[str] = []
    e_orig, f_orig = estado.lock, sessao._lock_fita
    estado.lock = Espiao(e_orig, "estado", seq)
    sessao._lock_fita = Espiao(f_orig, "fita", seq)
    try:
        _app_para_snapshot(estado, sessao).snapshot_estado()
    finally:
        estado.lock, sessao._lock_fita = e_orig, f_orig
    return seq

def test_c4_a_primeira_aquisicao_e_a_mesma_nos_dois_lados():
    e = EstadoDeMercado(SIMB)
    s = SessaoA9(SIMB)

    coleta = _sequencia_coleta(e, s)
    ws = _sequencia_ws(e, s)

    assert coleta, "o caminho da coleta não adquiriu lock nenhum"
    assert ws, "o caminho do WS não adquiriu lock nenhum"

    assert coleta[0] == ws[0], (
        f"C4 REGREDIU: a primeira aquisição diverge.\n"
        f"  coleta: {coleta}\n"
        f"  WS    : {ws}\n"
        f"Ordens opostas = deadlock quando as janelas coincidem.")

def test_c4_o_ws_pega_estado_antes_de_fita():
    e = EstadoDeMercado(SIMB)
    s = SessaoA9(SIMB)

    ws = _sequencia_ws(e, s)
    assert "estado" in ws and "fita" in ws, ws
    assert ws.index("estado") < ws.index("fita"), (
        f"o WS adquiriu `fita` antes de `estado`: {ws}")

def test_c4_coleta_pega_estado_antes_de_fita():
    e = EstadoDeMercado(SIMB)
    s = SessaoA9(SIMB)

    coleta = _sequencia_coleta(e, s)
    assert "estado" in coleta, coleta
    if "fita" in coleta:
        assert coleta.index("estado") < coleta.index("fita"), coleta
