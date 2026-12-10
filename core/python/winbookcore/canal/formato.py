"""Servidor TCP do canal core -> app.

Framing: 4 bytes de tamanho (big-endian, u32) + 1 byte de tipo + corpo.

    tipo 1 = ESTADO (protobuf de Envelope)
    tipo 2 = ACK    (JSON UTF-8)
    tipo 3 = PONG   (JSON UTF-8)
    tipo 4 = ERRO   (JSON UTF-8)

O primeiro frame de cada conexao e um HELLO:
    tipo 5 = HELLO {versao_min, versao_max, encoding:"protobuf", token_ok}

Handshake: o cliente envia 1 byte de comando antes de receber:
    b'T' = pedir token. O servidor responde com o token em
    tipo 5, e o cliente confirma com o token. Sem token valido, o servidor
    fecha em 2 s. Isso existe porque TCP nao tem header para carregar o
    token como o WebSocket tinha na query string.

Por que TCP e nao WebSocket: no Electron o renderer nao abre socket. O
processo main abre e repassa por IPC. Para o framing ser o mesmo dos dois
lados, ele e explicito em vez de vir do protocolo.
"""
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

_CABECALHO = struct.Struct(">IB")     # tamanho do corpo, tipo
TAM_MAX = 4 * 1024 * 1024


def empacotar(tipo: int, corpo: bytes) -> bytes:
    """Um frame completo: [u32 tamanho][u8 tipo][corpo]."""
    if len(corpo) > TAM_MAX:
        raise ValueError(f"corpo {len(corpo)}B excede {TAM_MAX}B")
    return _CABECALHO.pack(len(corpo), tipo) + corpo


def desempacotar(buf: bytearray) -> tuple[list[tuple[int, bytes]], bytearray]:
    """Retira todos os frames completos do buffer.

    Devolve (frames, resto). Nao copia o corpo: fatia o buffer recebido.
    """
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
