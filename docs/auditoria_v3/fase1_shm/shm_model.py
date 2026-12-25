"""Modelo de referencia do protocolo SHM (docs/SPEC_SHM.md) para teste concorrente.

Nao importa nada de core/ nem app/. Layout identico ao lido no codigo (SPEC §2):
- cabecalho global 64 B: "<IIIIQQ32x" (VERSAO, tamanho_slot, n_slots, rsv,
  seq_global @16, rsv)
- slot: prefixo "<QI" (seq, len) + corpo; base = 64 + slot * tamanho_slot
- slot = (seq - 1) % n_slots
"""
from __future__ import annotations

import os
import struct
from pathlib import Path

VERSAO = 1
CABECALHO = 64
CAB_SEQ_OFF = 16
PREFIXO_SLOT = struct.Struct("<QI")
CAB = struct.Struct("<IIIIQQ32x")
CAB_SEQ = struct.Struct("<Q")
CAB_C = struct.Struct("<IIIIQQ")
MARCA_EM_ESCRITA = 0xFFFFFFFF


class EscritorSHM:
    """Escritor conforme SPEC §4: marca slot em escrita, corpo, prefixo final,
    depois seq global (commit). Fence = ordem de syscalls (sem reordenacao)."""

    def __init__(self, caminho: str | os.PathLike, n_slots: int = 8,
                 tamanho_slot: int = 64 * 1024):
        self.caminho = Path(caminho)
        self.n_slots = n_slots
        self.tamanho_slot = tamanho_slot
        self.seq = 0
        self.fd = -1

    @property
    def total(self) -> int:
        return CABECALHO + self.n_slots * self.tamanho_slot

    def abrir(self) -> "EscritorSHM":
        self.fd = os.open(self.caminho, os.O_CREAT | os.O_RDWR, 0o600)
        os.ftruncate(self.fd, self.total)
        cab = CAB.pack(VERSAO, self.tamanho_slot, self.n_slots, 0, 0, 0)
        os.pwrite(self.fd, cab, 0)
        return self

    def publicar(self, corpo: bytes) -> int:
        if self.fd < 0:
            raise RuntimeError("escritor fechado")
        limite = self.tamanho_slot - PREFIXO_SLOT.size
        if len(corpo) > limite:
            raise ValueError("corpo excede slot")
        self.seq += 1
        slot = (self.seq - 1) % self.n_slots
        base = CABECALHO + slot * self.tamanho_slot
        # 1) marca em escrita: seq | 1 (impar) e len = MARCA
        os.pwrite(self.fd, PREFIXO_SLOT.pack(self.seq | 1, MARCA_EM_ESCRITA), base)
        # 2) corpo
        os.pwrite(self.fd, corpo, base + PREFIXO_SLOT.size)
        # 3) prefixo final
        os.pwrite(self.fd, PREFIXO_SLOT.pack(self.seq, len(corpo)), base)
        # 4) commit: seq global
        os.pwrite(self.fd, CAB_SEQ.pack(self.seq), CAB_SEQ_OFF)
        return self.seq

    def fechar(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1


class LeitorSHM:
    """Leitor conforme SPEC §5: revalida seq global ANTES e DEPOIS da copia do
    corpo, detecta rasgo, descarta, re-tenta (limitado) e contabiliza saltos."""

    def __init__(self, caminho: str | os.PathLike, max_tentativas: int = 3):
        self.caminho = Path(caminho)
        self.fd = -1
        self.tamanho_slot = 0
        self.n_slots = 0
        self.ultima_seq = 0
        self.lidos = 0
        self.descartados = 0
        self.saltos = 0
        self.reinicios = 0
        self.erro: str | None = None
        self.max_tentativas = max_tentativas

    def abrir(self) -> bool:
        try:
            self.fd = os.open(self.caminho, os.O_RDONLY)
        except OSError as e:
            self.erro = str(e)
            return False
        cab = os.pread(self.fd, CABECALHO, 0)
        if len(cab) < CAB_C.size:
            self.erro = "cabecalho curto"
            self.fechar()
            return False
        versao, tam, n, _r, _seq, _r2 = CAB_C.unpack_from(cab, 0)
        if versao != VERSAO or tam == 0 or n == 0:
            self.erro = f"cabecalho invalido (versao={versao})"
            self.fechar()
            return False
        self.tamanho_slot = tam
        self.n_slots = n
        self.erro = None
        return True

    def fechar(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def _tentativa(self, checar_escrita_no_meio):
        """Uma tentativa de leitura atomica. Devolve bytes, None (sem novidade)
        ou False (descartado -> re-tentar)."""
        cab0 = os.pread(self.fd, CABECALHO, 0)
        if len(cab0) < CAB_C.size:
            self.erro = "cabecalho curto"
            return None
        _v, _t, _n, _r, g1, _r2 = CAB_C.unpack_from(cab0, 0)
        if not g1:
            return None
        if g1 == self.ultima_seq:
            return None
        if g1 < self.ultima_seq:
            self.reinicios += 1
            self.ultima_seq = 0
        slot = (g1 - 1) % self.n_slots
        base = CABECALHO + slot * self.tamanho_slot
        pre = os.pread(self.fd, PREFIXO_SLOT.size, base)
        if len(pre) < PREFIXO_SLOT.size:
            self.descartados += 1
            return False
        seq_slot, tam = PREFIXO_SLOT.unpack(pre)
        if seq_slot != g1 or tam == 0 or tam == MARCA_EM_ESCRITA \
                or tam > self.tamanho_slot - PREFIXO_SLOT.size:
            self.descartados += 1
            return False
        if checar_escrita_no_meio is not None:
            checar_escrita_no_meio("pos_pre")
        corpo = os.pread(self.fd, tam, base + PREFIXO_SLOT.size)
        if len(corpo) < tam:
            self.descartados += 1
            return False
        # REVALIDACAO POS-COPIA (SPEC §5.5)
        cab1 = os.pread(self.fd, CABECALHO, 0)
        if len(cab1) < CAB_C.size:
            self.descartados += 1
            return False
        _v2, _t2, _n2, _r3, g2, _r4 = CAB_C.unpack_from(cab1, 0)
        pre2 = os.pread(self.fd, PREFIXO_SLOT.size, base)
        if len(pre2) < PREFIXO_SLOT.size:
            self.descartados += 1
            return False
        seq_slot2, tam2 = PREFIXO_SLOT.unpack(pre2)
        if g2 != g1 or seq_slot2 != g1 or tam2 != tam:
            self.descartados += 1
            return False
        if self.ultima_seq and g1 > self.ultima_seq:
            self.saltos += g1 - self.ultima_seq - 1
        self.ultima_seq = g1
        self.lidos += 1
        return corpo

    def ler(self, checar_escrita_no_meio=None) -> bytes | None:
        if self.fd < 0:
            return None
        for _ in range(self.max_tentativas):
            if checar_escrita_no_meio is not None:
                checar_escrita_no_meio("tentativa")
            r = self._tentativa(checar_escrita_no_meio)
            if r is False:
                continue
            return r
        return None

    def stats(self) -> dict:
        return {"lidos": self.lidos, "descartados": self.descartados,
                "saltos": self.saltos, "reinicios": self.reinicios,
                "ultimaSeq": self.ultima_seq, "erro": self.erro}
