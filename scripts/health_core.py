"""Healthcheck do core: veredito pelo canal REAL.

O canal deixou de ser TCP :8766 e virou anel em /dev/shm (o app lê de lá).
Este health ficou apontado para a porta antiga: o core ficava UP, coletando e
publicando, e o container era marcado `unhealthy` — todo `docker compose`
emitia o aviso e ninguém confiava no status.

Régua: SHM fresco (o core reescreve o anel a cada ciclo) = saudável. Se o anel
não existir, cai no TCP — útil quando WBL_CANAL=ws ainda estiver em uso.
"""
from __future__ import annotations

import os
import struct
import sys
import time

SHM = os.getenv("WBL_SHM_PATH") or f"/dev/shm/{os.getenv('WBL_SHM', 'winbooklab')}"
IDADE_MAX_S = float(os.getenv("WBL_HEALTH_SHM_IDADE_MAX_S", "15"))

HOST = os.getenv("WBL_HEALTH_HOST", "127.0.0.1")
PORTA = int(os.getenv("WBL_HEALTH_PORTA", os.getenv("WBL_TCP_PORT", "8766")))
LEITURA_S = float(os.getenv("WBL_HEALTH_LEITURA_S", "5"))

CAB = 5
TIPO_ESTADO = 1
CABECALHO = 64


def idade_shm(caminho: str) -> float:
    try:
        return time.time() - os.stat(caminho).st_mtime
    except OSError:
        return float("inf")


def checa_shm(caminho: str) -> tuple[bool, str] | None:
    """None = não há anel (cai no TCP). (True/False, motivo) caso contrário."""
    if not os.path.exists(caminho):
        return None
    idade = idade_shm(caminho)
    if idade > IDADE_MAX_S:
        return False, f"SHM parado há {idade:.0f}s (>{IDADE_MAX_S:.0f}s): core sem publicar"
    # O anel é escrito; só we care que exista e esteja fresco.
    if idade < 0:
        return False, "SHM com mtime no futuro"
    return True, f"SHM fresco ({idade:.1f}s)"


def _um_frame() -> dict | None:
    """Le um frame de estado do canal TCP (modo legado)."""
    import socket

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
                if tipo != TIPO_ESTADO:
                    continue
                return {"_bytes": len(corpo)}


def main() -> int:
    try:
        shm = checa_shm(SHM)
    except Exception as e:  # noqa: BLE001
        print(f"erro ao ler {SHM}: {type(e).__name__}: {str(e)[:120]}")
        return 2

    if shm is not None:
        ok, motivo = shm
        print(motivo)
        return 0 if ok else 1

    try:
        dados = _um_frame()
    except Exception as e:  # noqa: BLE001 — health nunca estoura, sempre responde
        print(f"sem SHM e sem TCP em {HOST}:{PORTA}: {type(e).__name__}: {str(e)[:120]}")
        return 2

    if dados is None:
        print("conectou mas nao veio frame de estado")
        return 2
    print(f"canal tcp entregando ({dados['_bytes']}B por frame)")
    return 0 if dados.get("_bytes") else 1


if __name__ == "__main__":
    sys.exit(main())
