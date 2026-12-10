"""Canal por memoria compartilhada: o core escreve, o app le.

O arquivo vive em /dev/shm, que o kernel mantem em RAM — ler dele nunca toca
disco. Nao ha mmap nem addon nativo: o app faz pread no offset do slot, que e
API estavel do Node.

Layout do arquivo (little-endian):

    cabecalho, 64 bytes
        0   u32  versao do formato
        4   u32  tamanho do slot
        8   u32  numero de slots
        12  u32  reservado
        16  u64  sequencia do ultimo frame publicado
        24  u64  reservado
        32  32B  reservado

    slots, n_slots * tamanho_slot
        cada slot: [u64 sequencia][u32 tamanho][corpo protobuf...]

O escritor so publica depois que o slot esta inteiro, atualizando a sequencia
no cabecalho por ultimo. Quem le compara a sequencia do slot com a do
cabecalho: se diferem, o frame estava sendo escrito e e descartado.
"""
from __future__ import annotations

import logging
import os
import struct
import time
from pathlib import Path

log = logging.getLogger("core.shm")

VERSAO = 1
CABECALHO = 64
_PREFIXO_SLOT = struct.Struct("<QI")   # sequencia, tamanho
CAB_SEQ = struct.Struct("<Q")
CAB_SEQ_OFF = 16


class CanalSHM:
    def __init__(self, nome: str = "winbooklab", n_slots: int = 8,
                 tamanho_slot: int = 64 * 1024, dir_shm: str = "/dev/shm"):
        self.nome = nome
        self.n_slots = n_slots
        self.tamanho_slot = tamanho_slot
        self.caminho = Path(dir_shm) / nome
        self.sequencia = 0
        self.publicados = 0
        self.descartados = 0
        self._fd = -1

    @property
    def total(self) -> int:
        return CABECALHO + self.n_slots * self.tamanho_slot

    def abrir(self) -> "CanalSHM":
        self._fd = os.open(self.caminho, os.O_CREAT | os.O_RDWR, 0o600)
        os.ftruncate(self._fd, self.total)
        self._escreve_cabecalho()
        log.info("shm em %s (%d slots de %dB)", self.caminho, self.n_slots,
                 self.tamanho_slot)
        return self

    def _escreve_cabecalho(self) -> None:
        cab = struct.pack("<IIIIQQ32x", VERSAO, self.tamanho_slot, self.n_slots,
                          0, self.sequencia, 0)
        os.pwrite(self._fd, cab, 0)

    def publicar(self, corpo: bytes) -> bool:
        """Grava um frame e publica. False se o corpo nao coube no slot."""
        if self._fd < 0:
            return False
        limite = self.tamanho_slot - _PREFIXO_SLOT.size
        if len(corpo) > limite:
            self.descartados += 1
            return False

        self.sequencia += 1
        slot = (self.sequencia - 1) % self.n_slots
        base = CABECALHO + slot * self.tamanho_slot

        # cabecalho do slot primeiro, sequencia no cabecalho global por ultimo:
        # quem le ve os dois diferentes enquanto o corpo nao esta inteiro.
        os.pwrite(self._fd, _PREFIXO_SLOT.pack(self.sequencia, len(corpo)), base)
        os.pwrite(self._fd, corpo, base + _PREFIXO_SLOT.size)
        os.pwrite(self._fd, CAB_SEQ.pack(self.sequencia), CAB_SEQ_OFF)

        self.publicados += 1
        return True

    def fechar(self) -> None:
        if self._fd >= 0:
            try:
                os.close(self._fd)
            finally:
                self._fd = -1
        try:
            self.caminho.unlink()
        except FileNotFoundError:
            pass

    def stats(self) -> dict:
        return {"publicados": self.publicados, "descartados": self.descartados,
                "sequencia": self.sequencia, "caminho": str(self.caminho)}
