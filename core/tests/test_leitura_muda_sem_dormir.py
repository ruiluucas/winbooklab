from __future__ import annotations

import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.infra.wiring import montar  # noqa: E402

class _Sessao:
    ponte = "ligada"

class _Estado:

    def __init__(self):
        self.snapshot = None
        self.n_tick = 0
        self.inicio = time.time()
        import threading
        self.lock = threading.RLock()

def _app(estado):
    app = montar.__wrapped__() if hasattr(montar, "__wrapped__") else None
    return app, estado

def _chama(estado, sessao, pausa_s):
    from winbookcore.infra.wiring import Aplicacao
    a = Aplicacao.__new__(Aplicacao)
    a.estado = estado
    a.sessao = sessao
    a.watchdog = None
    a._marca_anterior = None
    return a.leitura_muda(pausa_s)

class _Snap:
    def __init__(self, t):
        self.t_recv_ns = t

def test_modo_sem_dormir_nao_bloqueia():
    e = _Estado()
    t0 = time.perf_counter()
    _chama(e, _Sessao(), 0)
    decorrido = time.perf_counter() - t0
    assert decorrido < 0.1, (
        f"levou {decorrido*1000:.0f} ms. Em modo 0 não pode dormir — é essa "
        f"espera que fazia o laço perder 80% das voltas.")

def test_modo_sem_dormir_detecta_fluxo_parado():
    e = _Estado()
    s = _Sessao()
    e.snapshot = _Snap(1000)
    e.n_tick = 50
    a = _app_de(e, s)
    a.leitura_muda(0)
    assert a._marca_anterior is not None, "a 1ª chamada tem que guardar a marca"
    b, tk, _ = a._marca_anterior
    a._marca_anterior = (b, tk, time.time() - 2.5)
    r = a.leitura_muda(0)
    assert r["algum"] is True, (
        f"fluxo congelado não foi detectado: {r}")
    assert r["book"] and r["tick"]

def test_modo_sem_dormir_nao_acusa_fluxo_vivo():
    e = _Estado()
    s = _Sessao()
    e.snapshot = _Snap(1000)
    e.n_tick = 50
    _chama(e, s, 0)
    e.snapshot = _Snap(2000)
    e.n_tick = 60
    r = _chama(e, s, 0)
    assert r["algum"] is False, f"falso positivo: {r}"

def _app_de(estado, sessao):
    from winbookcore.infra.wiring import Aplicacao
    a = Aplicacao.__new__(Aplicacao)
    a.estado = estado
    a.sessao = sessao
    a.watchdog = None
    a._marca_anterior = None
    return a

def _chama2(estado, sessao, pausa_s):
    return _app_de(estado, sessao).leitura_muda(pausa_s)

def test_primeira_chamada_nao_opina():
    e = _Estado()
    r = _chama(e, _Sessao(), 0)
    assert r == {"book": False, "tick": False, "qualquer": False, "algum": False}

def test_chegada_cedo_demais_nao_opina():
    e = _Estado()
    s = _Sessao()
    e.snapshot = _Snap(1000)
    e.n_tick = 50
    _chama(e, s, 0)
    r = _chama(e, s, 0)
    assert r["algum"] is False
