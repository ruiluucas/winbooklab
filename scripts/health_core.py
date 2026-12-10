from __future__ import annotations

import json
import os
import socket
import struct
import sys

HOST = os.getenv("WBL_HEALTH_HOST", "127.0.0.1")
PORTA = int(os.getenv("WBL_HEALTH_PORTA", os.getenv("WBL_TCP_PORT", "8766")))
LEITURA_S = float(os.getenv("WBL_HEALTH_LEITURA_S", "5"))
IDADE_MAX_S = float(os.getenv("WBL_HEALTH_IDADE_MAX_S", "10"))

CAB = 5
TIPO_ESTADO = 1
TIPO_HELLO = 5


def _um_frame() -> dict | None:
    """Le um frame de estado do canal TCP do core.

    O protocolo e [u32 tamanho][u8 tipo][corpo]; o handshake manda 'T' e o
    token numa linha. Aqui o core so precisa responder um estado — nao faz
    sentido reusar o cliente do app, que depende do preload do Electron.
    """
    token = (os.getenv("WBL_WS_TOKEN") or "").strip()
    with socket.create_connection((HOST, PORTA), timeout=LEITURA_S) as s:
        s.settimeout(LEITURA_S)
        if token:
            s.sendall(b"T" + token.encode() + b"\n")

        buf = bytearray()
        while True:
            dado = s.recv(65536)
            if not dado:
                return None
            buf.extend(dado)
            while len(buf) >= CAB:
                n, tipo = struct.unpack_from(">IB", buf, 0)
                if len(buf) < CAB + n:
                    break
                corpo = bytes(buf[CAB:CAB + n])
                del buf[:CAB + n]
                if tipo == TIPO_HELLO:
                    continue
                if tipo != TIPO_ESTADO:
                    continue
                # nao decodifica protobuf: o health so precisa saber que o
                # canal entrega, e o veredito de frescor vem do proprio core.
                return {"_bytes": len(corpo)}


def avaliar(dados: dict) -> tuple[bool, str]:
    if dados.get("_bytes"):
        return True, f"canal tcp entregando ({dados['_bytes']}B por frame)"
    return False, "frame de estado vazio"


def main() -> int:
    try:
        dados = _um_frame()
    except Exception as e:  # noqa: BLE001 — health nunca estoura, sempre responde
        print(f"sem resposta do core em tcp://{HOST}:{PORTA}: "
              f"{type(e).__name__}: {str(e)[:120]}")
        return 2

    if dados is None:
        print("conectou mas nao veio frame de estado")
        return 2

    ok, motivo = avaliar(dados)
    print(motivo)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
