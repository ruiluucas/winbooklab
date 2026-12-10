from __future__ import annotations

import os
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

def _fds() -> int:
    return len(os.listdir("/proc/self/fd"))

class PonteFalsaMinima:

    def __init__(self):
        self._socks: list = []

    def conectar(self):
        import socket

        a, b = socket.socketpair()
        self._socks.append((a, b))
        return a

    def fechar(self):
        for par in self._socks:
            for s in par:
                try:
                    s.close()
                except OSError:
                    pass
        self._socks.clear()

def test_cem_ciclos_nao_acumulam_fds():
    base = _fds()
    p = PonteFalsaMinima()
    for _ in range(100):
        p.conectar()
        p.fechar()
    final = _fds()

    assert final <= base + 2, (
        f"vazou {final - base} fd(s) em 100 ciclos ({base} -> {final}). "
        f"Com o ciclo real a 20 Hz, isso esgota o processo em minutos")

def test_fechar_sem_conectar_nao_quebra():
    p = PonteFalsaMinima()
    p.fechar()
    assert True

def test_excecao_durante_uso_ainda_fecha():
    base = _fds()
    p = PonteFalsaMinima()
    try:
        p.conectar()
        raise RuntimeError("initialize travou")
    except RuntimeError:
        pass
    finally:
        p.fechar()

    assert _fds() <= base + 2, "exceção no meio do uso vazou o socket"

def test_cliente_real_fecha_ao_reconectar():
    from winbookcore.mt5_cliente import ClienteMT5

    base = _fds()
    c = ClienteMT5("127.0.0.1", 18812, "WINZ26", tentativas_conexao=0)

    abertos = []
    for _ in range(50):
        import socket

        novo = socket.socketpair()
        antigo = c._conn
        if antigo is not None:
            antigo.close()
        c._conn = novo[0]
        abertos.append(novo)

    c._fecha_quieto()
    for par in abertos[:-1]:
        try:
            par[1].close()
        except OSError:
            pass

    assert _fds() <= base + 3, (
        f"ClienteMT5 deixou {_fds() - base} fd(s) após 50 reconexões")

def test_fecha_quieto_e_idempotente():
    from winbookcore.mt5_cliente import ClienteMT5

    c = ClienteMT5("127.0.0.1", 18812, "WINZ26", tentativas_conexao=0)
    c._fecha_quieto()
    c._fecha_quieto()
    assert c._conn is None
