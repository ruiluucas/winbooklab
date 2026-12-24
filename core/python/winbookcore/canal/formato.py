from __future__ import annotations

import asyncio
import json
import logging
import struct
import time

log = logging.getLogger("core.tcp")

TIPO_ESTADO = 1
TIPO_ACK = 2
TIPO_PONG = 3
TIPO_ERRO = 4
TIPO_HELLO = 5

_CABECALHO = struct.Struct(">IB")
TAM_MAX = 4 * 1024 * 1024

def empacotar(tipo: int, corpo: bytes) -> bytes:
    ""
    if len(corpo) > TAM_MAX:
        raise ValueError(f"corpo {len(corpo)}B excede {TAM_MAX}B")
    return _CABECALHO.pack(len(corpo), tipo) + corpo

def desempacotar(buf: bytearray) -> tuple[list[tuple[int, bytes]], bytearray]:
    frames: list[tuple[int, bytes]] = []
    while len(buf) >= _CABECALHO.size:
        n, tipo = _CABECALHO.unpack_from(buf, 0)
        if n > TAM_MAX:
            raise ValueError(f"frame de {n}B excede o teto")
        fim = _CABECALHO.size + n
        if len(buf) < fim:
            break
        frames.append((tipo, bytes(buf[_CABECALHO.size:fim])))
        del buf[:fim]
    return frames, buf
