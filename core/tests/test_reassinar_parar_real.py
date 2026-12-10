from __future__ import annotations

import os
import socket
import sys
import threading
import time

import pytest

AQUI = os.path.dirname(os.path.abspath(__file__))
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

def _vivas() -> list[str]:
    return sorted(t.name for t in threading.enumerate()
                  if t.name in ("book", "tick"))

def _espera(predicado, limite=5.0) -> bool:
    t0 = time.time()
    while time.time() - t0 < limite:
        if predicado():
            return True
        time.sleep(0.02)
    return False

@pytest.fixture
def coletor_ligado():
    porta = _porta_livre()
    p = PonteFalsa(porta=porta, preco=172_000.0).iniciar()
    e = EstadoDeMercado(SIMB)
    c = Coletor(SIMB, fonte_book=None, fonte_tick=None,
                host="127.0.0.1", port=porta,
                coletar=ColetarSnapshot(e, SessaoA9(SIMB)),
                sessao=SessaoA9(SIMB))
    c.prepara()
    c.iniciar()
    assert _espera(lambda: len(c._threads) == 2), "as duas threads não subiram"
    yield c
    try:
        c.parar()
    except Exception:
        pass
    try:
        p.parar()
    except Exception:
        pass

def test_c2_parar_concorrente_com_reassinar_nao_deixa_thread(coletor_ligado):
    c = coletor_ligado
    if hasattr(c, "_ultimo_reassinar"):
        c._ultimo_reassinar = 0.0

    parou = threading.Event()

    def parar_de_outra_thread():
        time.sleep(0.02)
        c.parar()
        parou.set()

    t = threading.Thread(target=parar_de_outra_thread, name="parador",
                         daemon=True)
    t.start()
    try:
        c.reassinar("book")
    except Exception as e:  # noqa: BLE001 — corrida pode fazer reassinar falhar
        _ = e
    t.join(10.0)
    assert parou.is_set(), "parar() não terminou"

    time.sleep(0.5)
    vivas = _vivas()
    assert vivas == [], (
        f"C2: thread viva depois de parar(): {vivas}. "
        f"`parar()` e `reassinar()` disputaram `_threads`/`_eventos` sem "
        f"lock comum; a thread criada na janela sobreviveu ao fechamento "
        f"das fontes RPyC.")
    assert c._threads == [], f"_threads mentindo: {c._threads}"
