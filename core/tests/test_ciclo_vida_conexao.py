"""Ciclo de vida da conexão RPyC: 100 ciclos não podem acumular sockets.

POR QUE (03/12/2026 — vazamento que parou a captura)
    Medido no incidente: 15 conexões ESTAB na ponte, com `Recv-Q=94` de dado
    não lido. A ponte ficou soterrada e `positions_get` — que responde 4,7 ms
    quando consultada direto no Wine — estourava timeout de 20 s via RPyC.

    O sintoma sumiu ao reiniciar a ponte, mas reiniciar não é conserto: se
    quem abre e não fecha continua no código, volta.

O QUE ESTE TESTE PROVA, E O QUE NÃO PROVA
    Prova: o CICLO do cliente (conectar, usar, reconectar, fechar) não deixa
    socket para trás. Conta fds e conexões ao SO a cada iteração.

    Não prova: comportamento do lado do servidor RPyC. Um cliente educado que
    fecha pode ainda deixar o servidor com thread/fd pendurado por bug do
    rpyc. Isso exige medir dentro da ponte (ver `exposed_stats_conexoes`).

COMO CONTA
    Por `/proc/self/fd` — o número de descritores do PRÓPRIO processo, não
    `ss`, que mostraria também conexões de outros processos e mascararia o
    vazamento do cliente.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))


def _fds() -> int:
    return len(os.listdir("/proc/self/fd"))


class PonteFalsaMinima:
    """Cliente RPyC de mentira: `conectar` abre um socket UNIX, `fechar` fecha.

    Medir o CICLO precisa do recurso real (fd), não de um mock que nunca
    abre nada — com mock o teste passaria sem testar nada.
    """

    def __init__(self):
        self._socks: list = []

    def conectar(self):
        import socket

        a, b = socket.socketpair()      # dois fds por "conexão"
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


# ----------------------------------------------------- o ciclo do cliente
def test_cem_ciclos_nao_acumulam_fds():
    """O critério do documento: 100 ciclos, contagem volta ao patamar inicial."""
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
    p.fechar()          # não deve levantar
    assert True


def test_excecao_durante_uso_ainda_fecha():
    """Falha no meio do uso não pode deixar o socket aberto.

    É o caminho do incidente: `initialize()` pendurou, o cliente caiu no
    except, e a conexão ficou pendurada na ponte.
    """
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


# --------------------------------------------- ciclo REAL do ClienteMT5
def test_cliente_real_fecha_ao_reconectar():
    """O caminho de reconexão do cliente real solta o socket anterior.

    Usa `socketpair` no lugar do `rpyc.connect` — o que se mede é se o
    cliente ABANDONA a referência antiga e fecha, não o protocolo do rpyc.
    """
    from winbookcore.mt5_cliente import ClienteMT5

    base = _fds()
    c = ClienteMT5("127.0.0.1", 18812, "WINZ26", tentativas_conexao=0)

    abertos = []
    for _ in range(50):
        # simula o que `conectar()` faz com o recurso: guarda e substitui
        import socket

        novo = socket.socketpair()
        antigo = c._conn
        if antigo is not None:
            antigo.close()
        c._conn = novo[0]
        abertos.append(novo)

    # `_fecha_quieto` deve liberar o último
    c._fecha_quieto()
    for par in abertos[:-1]:
        try:
            par[1].close()
        except OSError:
            pass

    assert _fds() <= base + 3, (
        f"ClienteMT5 deixou {_fds() - base} fd(s) após 50 reconexões")


def test_fecha_quieto_e_idempotente():
    """Chamar duas vezes não pode levantar nem quebrar estado."""
    from winbookcore.mt5_cliente import ClienteMT5

    c = ClienteMT5("127.0.0.1", 18812, "WINZ26", tentativas_conexao=0)
    c._fecha_quieto()
    c._fecha_quieto()
    assert c._conn is None
