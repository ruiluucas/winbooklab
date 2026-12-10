from __future__ import annotations

import os
import sys
import threading
import time

import pytest

pytestmark = pytest.mark.lento

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.adaptadores.coletor import (  # noqa: E402
    FALHAS_PARA_RECONECTAR, RECONEXAO_ESPERA_BASE_S, RECONEXAO_ESPERA_TETO_S,
    _Leitor,
)
from winbookcore.portas.fonte_mercado import ErroDeFonte  # noqa: E402

class Estado:
    def __init__(self):
        self.erros = []

class Aplica:
    def __init__(self):
        self.estado = Estado()

class Fonte:

    def __init__(self):
        self.reconexoes = 0

    def reconectar(self, parar=None):
        self.reconexoes += 1
        return True

def _leitor(fonte=None):
    lev = _Leitor.__new__(_Leitor)
    threading.Thread.__init__(lev, name="teste", daemon=True)
    lev.aplica = Aplica()
    lev.fonte = fonte or Fonte()
    lev.parar_ev = threading.Event()
    lev.falhas = 0
    lev._espera_reconexao = RECONEXAO_ESPERA_BASE_S
    return lev

def test_backoff_dobra_ate_o_teto():
    lev = _leitor()
    vistos = []
    for _ in range(8):
        lev._espera_reconexao = min(lev._espera_reconexao * 2,
                                    RECONEXAO_ESPERA_TETO_S)
        vistos.append(lev._espera_reconexao)
    assert vistos == [4.0, 8.0, 16.0, 30.0, 30.0, 30.0, 30.0, 30.0]
    assert max(vistos) == RECONEXAO_ESPERA_TETO_S

def test_sucesso_zera_o_backoff():
    lev = _leitor()
    lev._espera_reconexao = RECONEXAO_ESPERA_TETO_S
    lev.falhas = 5
    lev._sucesso()
    assert lev.falhas == 0
    assert lev._espera_reconexao == RECONEXAO_ESPERA_BASE_S

def test_nao_reconecta_antes_de_tres_falhas():
    fonte = Fonte()
    lev = _leitor(fonte)
    lev._espera_reconexao = 0.001
    for _ in range(FALHAS_PARA_RECONECTAR - 1):
        assert lev._trata_falha("tick", ErroDeFonte("timeout")) is True
    assert fonte.reconexoes == 0, "reconectou cedo demais"

def test_espera_antes_de_reconectar():
    fonte = Fonte()
    lev = _leitor(fonte)
    lev._espera_reconexao = 0.05
    lev.falhas = FALHAS_PARA_RECONECTAR - 1

    t0 = time.perf_counter()
    lev._trata_falha("tick", ErroDeFonte("morreu"))
    dt = time.perf_counter() - t0

    assert fonte.reconexoes == 1
    assert dt >= 0.04, f"reconectou em {dt:.3f}s — sem espera"

def test_rajada_de_falhas_nao_vira_rajada_de_conexoes():
    from tests.relogio_falso import RelogioFalso

    fonte = Fonte()
    lev = _leitor(fonte)
    relogio = RelogioFalso()
    lev.parar_ev = relogio
    lev._espera_reconexao = 0.01

    for _ in range(20):
        lev._trata_falha("tick", ErroDeFonte("timeout"))

    assert fonte.reconexoes <= 7, f"{fonte.reconexoes} reconexões em 20 falhas"
    assert fonte.reconexoes >= 1, "nenhuma reconexão depois de 20 falhas"

    backoff = [t for t in relogio.esperas if t != 0.5]
    assert backoff, "nenhum backoff foi esperado — reconectou sem freio"
    assert backoff == sorted(backoff), (
        f"backoff não é monotônico: {backoff}")
    dobrando = all(abs(b / a - 2.0) < 1e-9
                   for a, b in zip(backoff, backoff[1:]))
    assert dobrando, f"backoff não dobra a cada vez: {backoff}"
    from winbookcore.adaptadores.coletor import RECONEXAO_ESPERA_TETO_S
    assert max(backoff) <= RECONEXAO_ESPERA_TETO_S

def test_erros_nao_crescem_sem_teto():
    fonte = Fonte()
    lev = _leitor(fonte)
    for _ in range(100):
        lev._registra_erro("tick: timeout")
    assert len(lev.aplica.estado.erros) <= 20, (
        f"erros cresceram para {len(lev.aplica.estado.erros)}")

def test_erro_repetido_nao_duplica():
    fonte = Fonte()
    lev = _leitor(fonte)
    for _ in range(50):
        lev._registra_erro("tick: mesma coisa")
    assert len(lev.aplica.estado.erros) <= 2

def test_parar_durante_a_espera_nao_reconecta():
    fonte = Fonte()
    lev = _leitor(fonte)
    lev._espera_reconexao = 5.0
    lev.falhas = FALHAS_PARA_RECONECTAR - 1
    lev.parar_ev.set()

    assert lev._trata_falha("tick", ErroDeFonte("x")) is False
    assert fonte.reconexoes == 0, "reconectou depois do sinal de parada"
