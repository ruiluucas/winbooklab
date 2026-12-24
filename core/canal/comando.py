from __future__ import annotations

import json
import logging
import os
import struct
from pathlib import Path

log = logging.getLogger("core.canal.comando")

VERSAO = 1
CABECALHO = 64
CABECALHO_E = CABECALHO
_CAB_E = struct.Struct("<IIIIQQ32x")
CAB_SEQ_OFF = 16
_PREFIXO_SLOT = struct.Struct("<QI")
_CAB_SEQ = struct.Struct("<Q")
_CAB_C = struct.Struct("<IIIIQQ")
if _CAB_E.size != _CAB_C.size + 32:
    raise AssertionError(
        "cabeçalhos divergiram: o de estado tem 32 B reservados a mais")

class CanalArquivo:

    def __init__(self, caminho: str | Path, lado: str, *,
                 n_slots: int = 32, tamanho_slot: int = 16 * 1024):
        if lado not in ("escrita", "leitura"):
            raise ValueError(f"lado invalido: {lado!r}")
        self.caminho = Path(caminho)
        self.lado = lado
        self.n_slots = n_slots
        self.tamanho_slot = tamanho_slot
        self.sequencia = 0
        self.publicados = 0
        self.descartados = 0
        self.erro: str | None = None
        self._fd = -1

    @property
    def total(self) -> int:
        return CABECALHO + self.n_slots * self.tamanho_slot

    def abrir(self) -> "CanalArquivo":
        try:
            if self.lado == "escrita":
                self.caminho.parent.mkdir(parents=True, exist_ok=True)
                self._fd = os.open(self.caminho,
                                   os.O_CREAT | os.O_RDWR | os.O_TRUNC, 0o600)
                os.ftruncate(self._fd, self.total)
                cab = struct.pack("<IIIIQQ32x", VERSAO, self.tamanho_slot,
                                  self.n_slots, 0, 0, 0)
                os.pwrite(self._fd, cab, 0)
            else:
                self._fd = os.open(self.caminho, os.O_RDONLY)
            self.erro = None
        except FileNotFoundError:
            self._fd = -1
            self.erro = "arquivo ausente"
        except OSError as e:
            self._fd = -1
            self.erro = str(e)
        return self

    def fechar(self) -> None:
        if self._fd >= 0:
            try:
                os.close(self._fd)
            finally:
                self._fd = -1
        if self.lado == "escrita":
            try:
                self.caminho.unlink()
            except FileNotFoundError:
                pass

    @property
    def aberto(self) -> bool:
        return self._fd >= 0

    def publicar(self, corpo: bytes | str | dict) -> bool:
        if self._fd < 0:
            return False
        if isinstance(corpo, dict):
            corpo = json.dumps(corpo, separators=(",", ":")).encode()
        elif isinstance(corpo, str):
            corpo = corpo.encode()
        limite = self.tamanho_slot - _PREFIXO_SLOT.size
        if len(corpo) > limite:
            self.descartados += 1
            log.warning("canal %s: corpo %dB excede o slot %dB",
                        self.caminho, len(corpo), limite)
            return False
        self.sequencia += 1
        slot = (self.sequencia - 1) % self.n_slots
        base = CABECALHO + slot * self.tamanho_slot
        try:
            os.pwrite(self._fd, _PREFIXO_SLOT.pack(self.sequencia, len(corpo)), base)
            os.pwrite(self._fd, corpo, base + _PREFIXO_SLOT.size)
            os.pwrite(self._fd, _CAB_SEQ.pack(self.sequencia), CAB_SEQ_OFF)
        except OSError as e:
            self.erro = str(e)
            self.descartados += 1
            return False
        self.publicados += 1
        return True

    def ler(self) -> bytes | None:
        if self._fd < 0:
            return None
        try:
            cab = os.pread(self._fd, CABECALHO, 0)
        except OSError as e:
            self.erro = str(e)
            return None
        if len(cab) < _CAB_C.size:
            return None
        _v, tam_slot, n_slots, _r, seq_global, _r2 = _CAB_C.unpack_from(cab, 0)
        if tam_slot:
            self.tamanho_slot = tam_slot
        if n_slots:
            self.n_slots = n_slots
        if not seq_global or seq_global == self.sequencia:
            return None
        slot = (seq_global - 1) % self.n_slots
        base = CABECALHO + slot * self.tamanho_slot
        try:
            pre = os.pread(self._fd, _PREFIXO_SLOT.size, base)
        except OSError as e:
            self.erro = str(e)
            return None
        if len(pre) < _PREFIXO_SLOT.size:
            return None
        seq_slot, tamanho = _PREFIXO_SLOT.unpack(pre)
        if seq_slot != seq_global or tamanho == 0 \
                or tamanho > self.tamanho_slot - _PREFIXO_SLOT.size:
            self.descartados += 1
            return None
        try:
            corpo = os.pread(self._fd, tamanho, base + _PREFIXO_SLOT.size)
        except OSError as e:
            self.erro = str(e)
            return None
        if len(corpo) < tamanho:
            return None
        return corpo

    def consumir(self) -> None:
        ""
        if self._fd < 0:
            return
        try:
            self.sequencia = _CAB_SEQ.unpack(
                os.pread(self._fd, 8, CAB_SEQ_OFF))[0]
        except OSError:
            pass

    def stats(self) -> dict:
        return {"lado": self.lado, "caminho": str(self.caminho),
                "aberto": self.aberto, "publicados": self.publicados,
                "descartados": self.descartados, "erro": self.erro}

class CanalComando:

    __slots__ = ("cmd", "rsp", "_ultimo", "_ultimo_app", "executados")

    def __init__(self, dir_shm: str = "/dev/shm", nome: str = "winbooklab"):
        base = Path(dir_shm)
        self.cmd = CanalArquivo(base / f"{nome}.cmd", "leitura",
                                n_slots=32, tamanho_slot=16 * 1024)
        self.rsp = CanalArquivo(base / f"{nome}.rsp", "escrita",
                                n_slots=32, tamanho_slot=64 * 1024)
        self._ultimo: tuple[int, int] = (0, 0)
        self._ultimo_app: str | None = None
        self.executados = 0

    def iniciar(self) -> "CanalComando":
        self.cmd.abrir()
        self.rsp.abrir()
        if not self.cmd.aberto:
            log.info("canal de comando: ainda sem %s (app não escreveu)", self.cmd.caminho)
        return self

    def parar(self) -> None:
        self.cmd.fechar()
        self.rsp.fechar()

    def _abre_lado_leitura_se_preciso(self) -> None:
        """O app cria o `cmd` quando arranca; antes disso não há o que ler."""
        if not self.cmd.aberto:
            self.cmd.abrir()

    def despachar(self, tratar) -> dict | None:
        self._abre_lado_leitura_se_preciso()
        if not self.cmd.aberto:
            return None
        corpo = self.cmd.ler()
        if corpo is None:
            return None
        try:
            msg = json.loads(corpo)
        except (ValueError, TypeError):
            self.cmd.consumir()
            return None
        if not isinstance(msg, dict):
            self.cmd.consumir()
            return None

        ident = (int(msg.get("epoch") or 0), int(msg.get("id") or 0))
        if self._ja_executado(ident):
            self.cmd.consumir()
            return None

        self._ultimo = ident
        rsp = self._resposta(msg, tratar)
        self.rsp.publicar(rsp)
        self.cmd.consumir()
        self.executados += 1
        return rsp

    def _ja_executado(self, ident: tuple[int, int]) -> bool:
        """(epoch, id) não maior que o último executado = repetição."""
        return ident <= self._ultimo and ident != (0, 0)

    def _resposta(self, msg: dict, tratar) -> dict:
        cmd = str(msg.get("cmd", "")).lower()
        base = {"id": msg.get("id"), "epoch": msg.get("epoch"),
                "cmd": cmd, "ts": _agora()}
        if cmd == "ping":
            return {**base, "tipo": "pong", "ok": True}
        try:
            r = tratar(msg)
        except Exception as e:
            log.exception("comando falhou: %s", msg)
            return {**base, "tipo": "ack", "ok": False,
                    "msg": f"erro: {str(e)[:120]}"}
        return {**base, "tipo": "ack", **(r or {})}

    def stats(self) -> dict:
        return {"executados": self.executados, "cmd": self.cmd.stats(),
                "rsp": self.rsp.stats()}

def _agora() -> float:
    import time
    return time.time()

__all__ = ["CanalArquivo", "CanalComando"]
