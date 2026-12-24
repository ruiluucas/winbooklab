from __future__ import annotations

import errno
import json
import logging
import os
import re
import secrets
import time
from dataclasses import asdict
from pathlib import Path

from ..dominio.intencao import (
    SEQ_INICIAL,
    SEQ_MAX,
    Intencao,
    novo_id,
)

log = logging.getLogger("core.diario")

_EINVAL = getattr(errno, "EINVAL", 22)
_ENOTSUP = getattr(errno, "ENOTSUP", getattr(errno, "EOPNOTSUPP", 95))
_ENOSYS = getattr(errno, "ENOSYS", 38)
_EROFS = getattr(errno, "EROFS", 30)

MAX_INTENCOES = 200

_MARCA_QUEBRADO = ".quebrado."

def id_agora(etapa: str) -> str:
    return novo_id(etapa, int(time.time() * 1000), secrets.token_hex(3))

class DiarioDeIntencoes:

    def __init__(self, caminho: str | Path, relogio=None) -> None:
        self.caminho = Path(caminho)
        self._relogio = relogio or time.time

    def _garante_dir(self) -> None:
        self.caminho.parent.mkdir(parents=True, exist_ok=True)

    def _carrega_container(self) -> dict:
        try:
            texto = self.caminho.read_text(encoding="utf-8")
        except FileNotFoundError:
            return {"proximo_seq": SEQ_INICIAL, "intencoes": []}
        try:
            dados = json.loads(texto)
        except json.JSONDecodeError:
            quebrado = self.caminho.with_name(
                self.caminho.name + _MARCA_QUEBRADO + str(int(self._relogio())))
            try:
                self.caminho.replace(quebrado)
            except OSError:
                pass
            return {"proximo_seq": SEQ_INICIAL, "intencoes": []}

        if isinstance(dados, list):
            return {"proximo_seq": _seq_de(dados), "intencoes": dados}
        if isinstance(dados, dict):
            itens = dados.get("intencoes")
            return {
                "proximo_seq": int(dados.get("proximo_seq") or _seq_de(itens or [])),
                "intencoes": itens if isinstance(itens, list) else [],
            }
        return {"proximo_seq": SEQ_INICIAL, "intencoes": []}

    def _grava_container(self, dados: dict) -> None:
        itens = dados.get("intencoes") or []
        self._grava({
            "proximo_seq": int(dados.get("proximo_seq") or SEQ_INICIAL),
            "intencoes": itens[-MAX_INTENCOES:],
        })

    def _grava(self, dados: dict) -> None:
        self._garante_dir()
        tmp = self.caminho.with_name(self.caminho.name + ".tmp")
        texto = json.dumps(dados, indent=1)
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(texto)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.caminho)
        except BaseException:
            try:
                tmp.unlink()
            except OSError:
                pass
            raise

        try:
            fd_dir = os.open(self.caminho.parent, os.O_RDONLY)
        except OSError as e:
            log.warning("[diario] nao consegui abrir o diretorio para fsync "
                        "(%s) — troca de nome sem garantia", e)
            return
        try:
            os.fsync(fd_dir)
        except OSError as e:
            if e.errno not in (_EINVAL, _ENOTSUP, _ENOSYS, _EROFS):
                raise
            log.warning("[diario] fsync de diretorio nao suportado (%s): "
                        "arquivo sincronizado, nome sem garantia", e)
        finally:
            os.close(fd_dir)

    def proximo_seq(self) -> int:
        dados = self._carrega_container()
        seq = int(dados.get("proximo_seq") or SEQ_INICIAL)
        novo_seq = seq
        for it in dados.get("intencoes", []):
            m = re.search(r"-(\d+)$", str(it.get("id") or ""))
            if m:
                novo_seq = max(novo_seq, int(m.group(1)) + 1)
        if novo_seq > SEQ_MAX:
            raise ValueError(
                f"contador passou de {SEQ_MAX} — arquivar o diario antes de "
                f"continuar; reutilizar numeros colidiria com ordens antigas")
        dados["proximo_seq"] = novo_seq + 1
        self._grava_container(dados)
        return novo_seq

    def registrar(self, it: Intencao) -> None:
        dados = self._carrega_container()
        dados.setdefault("intencoes", []).append(asdict(it))
        self._grava_container(dados)

    def atualizar(self, it: Intencao) -> None:
        dados = self._carrega_container()
        itens = dados.setdefault("intencoes", [])
        for i, d in enumerate(itens):
            if d.get("id") == it.id:
                itens[i] = asdict(it)
                break
        else:
            itens.append(asdict(it))
        self._grava_container(dados)

    def pendentes(self) -> list[Intencao]:
        return [self._de_dict(d) for d in self._carrega_container().get("intencoes", [])
                if d.get("estado") in ("criada", "indeterminada")]

    def todas(self) -> list[Intencao]:
        return [self._de_dict(d)
                for d in self._carrega_container().get("intencoes", [])]

    @staticmethod
    def _de_dict(d: dict) -> Intencao:
        campos = {k: d[k] for k in Intencao.__dataclass_fields__ if k in d}
        return Intencao(**campos)

def _seq_de(itens: list) -> int:
    maior = SEQ_INICIAL - 1
    for it in itens:
        if not isinstance(it, dict):
            continue
        m = re.search(r"-(\d+)$", str(it.get("id") or ""))
        if m:
            maior = max(maior, int(m.group(1)))
    return maior + 1 if maior >= SEQ_INICIAL else SEQ_INICIAL
