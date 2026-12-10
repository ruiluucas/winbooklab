"""Introspecção de sockets das conexões RPyC abertas.

Serve ao `stats_conexoes`: quantas conexões vivas, há quanto tempo, e quantos
bytes estão parados no buffer de recepção (sinal de cliente morto que não
fechou o socket). Tolera diferença de versão do rpyc: o caminho até o socket
muda (`_channel.stream.sock` numa, `_channel.sock` noutra).
"""
from __future__ import annotations

import array
import socket as _socket
import time

_CAMINHOS_ATE_SOCKET = (
    ("_channel", "stream", "sock"),
    ("_channel", "stream", "socket"),
    ("_channel", "sock"),
)


def socket_de(conn):
    for caminho in _CAMINHOS_ATE_SOCKET:
        obj = conn
        try:
            for attr in caminho:
                obj = getattr(obj, attr)
        except AttributeError:
            continue
        if obj is not None:
            return obj
    return None


def fd_de(sock) -> int | None:
    if sock is None or not hasattr(sock, "fileno"):
        return None
    try:
        fd = int(sock.fileno())
    except (OSError, ValueError):
        return None
    return fd if fd >= 0 else None


def bytes_pendentes(sock) -> int:
    """Quanto há no buffer de recepção do kernel (FIONREAD)."""
    if sock is None or not hasattr(sock, "fileno"):
        return 0
    try:
        fd = sock.fileno()
        if fd < 0:
            return 0
        buf = array.array("i", [0])
        _socket.ioctl(sock, 0x541B, buf)
        return int(buf[0])
    except (OSError, ValueError, AttributeError):
        return 0


def agora() -> float:
    return time.time()


class RegistroConexoes:
    """Conta e rastreia as conexões abertas por fd."""

    def __init__(self) -> None:
        self._aceitas = 0
        self._encerradas = 0
        self._abertas: dict[int, object] = {}
        self._inicio: dict[int, float] = {}

    def registrar(self, conn) -> None:
        self._aceitas += 1
        sock = socket_de(conn)
        fd = fd_de(sock)
        if fd is None:
            return
        self._abertas[fd] = sock
        self._inicio[fd] = agora()

    def esquecer(self, conn) -> None:
        self._encerradas += 1
        sock = socket_de(conn)
        fd = fd_de(sock)
        if fd is None:
            return
        self._abertas.pop(fd, None)
        self._inicio.pop(fd, None)

    def resumo(self) -> dict:
        vivas = []
        for fd, sock in list(self._abertas.items()):
            if fd_de(sock) is None:
                self._abertas.pop(fd, None)
                self._inicio.pop(fd, None)
                continue
            vivas.append(sock)

        return {
            "aceitas": self._aceitas,
            "encerradas": self._encerradas,
            "abertas": len(vivas),
            "recv_q": sum(bytes_pendentes(s) for s in vivas),
            "idades_s": sorted(int(agora() - t) for t in self._inicio.values()),
        }
