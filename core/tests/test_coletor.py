import os
import socket
import sys
import threading
import time

import pytest

pytestmark = pytest.mark.lento

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))
sys.path.insert(0, AQUI)

pytest.importorskip("rpyc")

from ponte_falsa import PonteFalsa  # noqa: E402
from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.adaptadores.coletor import Coletor  # noqa: E402

SIMB = "WINZ26"

def _porta_livre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]

def _espera(predicado, limite=3.0):
    t0 = time.time()
    while time.time() - t0 < limite:
        if predicado():
            return True
        time.sleep(0.02)
    return False

@pytest.fixture
def ponte():
    porta = _porta_livre()
    p = PonteFalsa(porta=porta, preco=172_000.0).iniciar()
    yield p, porta
    p.parar()

@pytest.fixture
def estado():
    e = EstadoDeMercado(SIMB)
    return e, ColetarSnapshot(e, SessaoA9(SIMB))

def _col(porta, estado_coleta):
    e, c = estado_coleta
    return Coletor(SIMB, fonte_book=None, fonte_tick=None,
                   host="127.0.0.1", port=porta, coletar=c, sessao=c.sessao)

def test_coletor_ligar_abre_as_duas_fontes_e_para_nao_deixa_thread(ponte, estado):
    _, porta = ponte
    c = _col(porta, estado)

    c.prepara()
    c.iniciar()
    entrou = _espera(lambda: estado[0].n_snap >= 3)
    assert entrou, "nenhum snapshot em 3 s com a ponte respondendo"
    assert len(c._threads) == 2

    c.parar()
    assert c._threads == []
    vivos = [t for t in threading.enumerate() if t.name in ("book", "tick")]
    assert vivos == [], f"thread viva depois de parar: {[t.name for t in vivos]}"

    n_antes = estado[0].n_snap
    c.prepara()
    c.iniciar()
    assert _espera(lambda: estado[0].n_snap > n_antes, 5.0), \
        "religou e não voltou a chegar snapshot (fonte ficou fechada)"
    c.parar()
    assert estado[0].n_snap > n_antes

def test_coletor_reprepara_sem_iniciar_nao_acumula_conexao(ponte, estado):
    _, porta = ponte
    c = _col(porta, estado)
    for i in range(6):
        c.prepara()
        c.parar()
        assert c._threads == [], f"ciclo {i}: thread viva"
    c.prepara()
    c.iniciar()
    assert _espera(lambda: estado[0].n_snap > 0, 3.0), "depois dos ciclos, não lê"
    c.parar()

def test_coletor_para_sozinho_quando_a_segunda_fonte_nao_conecta(estado):
    porta = _porta_livre()
    c = _col(porta, estado)
    with pytest.raises(Exception):
        c.prepara()
    for f in (c._fonte_book, c._fonte_tick):
        assert f is not None
        assert not f.vivo(), "fonte ficou conectada depois de prepara() falhar"
    assert c._threads == []

def test_coletor_iniciar_duas_vezes_nao_duplica_threads(ponte, estado):
    _, porta = ponte
    c = _col(porta, estado)
    c.prepara()
    c.iniciar()
    c.iniciar()
    assert len(c._threads) == 2
    threads = [t for t in threading.enumerate() if t.name in ("book", "tick")]
    assert len(threads) == 2, f"{len(threads)} threads de leitura"
    c.parar()

def test_coletor_parar_sem_iniciar_e_inofensivo(ponte, estado):
    _, porta = ponte
    c = _col(porta, estado)
    c.parar()
    assert c._threads == []
