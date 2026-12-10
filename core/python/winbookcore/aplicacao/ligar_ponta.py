from __future__ import annotations

import logging
import threading
from typing import Protocol, runtime_checkable

from ..dominio.parametros import CONFIRMACAO_REAL
from .sessao import SessaoA9

@runtime_checkable
class PontaDeMercado(Protocol):

    def prepara(self) -> object:
        ...

    def iniciar(self) -> object:
        ...

    def parar(self) -> object:
        ...

    def reassinar(self, qual: str) -> dict:
        ...

def _tipo(e: Exception) -> str:
    nome = type(e).__name__
    texto = str(e)
    if texto.startswith(nome + ":"):
        texto = texto[len(nome) + 1:]
    return texto.strip()[:200] or nome

class LigarPonta:

    def __init__(self, sessao: SessaoA9, ponta: PontaDeMercado | None):
        self.sessao = sessao
        self.ponta = ponta
        self.provedor = None
        self._armar_depois: tuple[str, str | None] | None = None
        self._reabrir_depois: tuple[str, str | None] | None = None
        self._reabrir_vigia: tuple[str, str | None] | None = None
        self._parado_manual: bool = False
        self._lock = threading.RLock()

    def ligada(self) -> bool:
        return self.sessao.ponte == "ligada"

    def abrir(self, modo: str, confirmacao: str | None) -> dict:
        with self._lock:
            return self._abrir(modo, confirmacao)

    def _abrir(self, modo: str, confirmacao: str | None) -> dict:
        s = self.sessao
        if self.ponta is None:
            return {"ok": False, "msg": "sem ponta de mercado montada"}
        if modo == "real" and confirmacao != CONFIRMACAO_REAL:
            return {"ok": False, "msg": "modo real exige confirmacao == CONFIRMO"}
        if s.ponte == "ligando":
            return {"ok": False, "msg": "ligando: aguarde o ack"}
        if s.ponte == "ligada":
            return self._armar(modo, confirmacao)

        s.ponte = "ligando"
        s.ponte_erro = None
        try:
            self.ponta.prepara()
        except Exception as e:  # noqa: BLE001 — ponte fora é situação normal
            s.ponte = "desligada"
            s.ponte_erro = _tipo(e)
            return {"ok": False, "msg": f"ponte fora: {s.ponte_erro}"}
        self._aquece()
        self.ponta.iniciar()
        s.ponte = "ligada"
        return self._armar(modo, confirmacao)

    def fechar(self, status_do_operador: bool = True) -> dict:
        with self._lock:
            return self._fechar(status_do_operador)

    def _fechar(self, status_do_operador: bool) -> dict:
        s = self.sessao
        if status_do_operador:
            self._reabrir_depois = None
            self._parado_manual = True
        s.ponte_erro = None
        desligou = s.ativo
        s.ativo = False
        if self.ponta is not None and s.ponte != "desligada":
            try:
                self.ponta.parar()
            except Exception as e:  # noqa: BLE001 — fechar não pode levantar
                s.ponte_erro = f"ao fechar: {_tipo(e)}"
            s.ponte = "desligada"
        return {"ok": True,
                "msg": "parado" if desligou else "ja estava parado"}

    def _armar(self, modo: str, confirmacao: str | None) -> dict:
        if not self.sessao.ja_tem_dia():
            self._armar_depois = (modo, confirmacao)
            return {"ok": True, "msg": f"ponte ligada em {modo} (aquecendo)"}
        self._armar_depois = None
        r = self.sessao.ligar(modo, confirmacao)
        return {"ok": r.get("ok", False), "msg": f"ponte: {r.get('msg', '')}"}

    def reassinar(self, qual: str) -> dict:
        if self.ponta is None:
            return {"ok": False, "qual": qual, "msg": "sem ponta montada"}
        fn = getattr(self.ponta, "reassinar", None)
        if fn is None:
            return {"ok": False, "qual": qual,
                    "msg": f"{type(self.ponta).__name__} nao suporta reassinar"}
        try:
            return fn(qual)
        except Exception as e:  # noqa: BLE001
            return {"ok": False, "qual": qual, "msg": str(e)[:200]}

    def pedir_reabrir(self) -> None:
        with self._lock:
            if self.sessao.ponte == "desligada":
                self._reabrir_depois = ("paper", None)

    def pedir_reabrir_vigia(self) -> None:
        with self._lock:
            if self.sessao.ponte == "desligada":
                self._reabrir_vigia = ("paper", None)

    def tem_pedido(self) -> bool:
        return self._reabrir_depois is not None

    def parado_manual(self) -> bool:
        return self._parado_manual

    def tem_pedido_vigia(self) -> bool:
        return self._reabrir_vigia is not None

    def cancelar_pedido_vigia(self) -> None:
        with self._lock:
            self._reabrir_vigia = None

    def religar_pendente(self) -> dict | None:
        if self._reabrir_depois is None:
            if self._reabrir_vigia is None:
                return None
            with self._lock:
                modo, confirmacao = self._reabrir_vigia
                self._reabrir_vigia = None
                return self._tenta_religar(modo, confirmacao, origem="vigia")
        with self._lock:
            modo, confirmacao = self._reabrir_depois
            err_antes = self.sessao.ponte_erro
            self._reabrir_depois = None
            self._reabrir_vigia = None
            self._parado_manual = False
            r = self._abrir(modo, confirmacao)
            s = self.sessao
            if s.ponte == "ligada" and s.ativo:
                return r
            self._reabrir_depois = (modo, confirmacao)
            if r.get("ok") or s.ponte_erro != err_antes:
                return r
            return None

    def _tenta_religar(self, modo: str, confirmacao: str | None,
                       origem: str) -> dict | None:
        err_antes = self.sessao.ponte_erro
        r = self._abrir(modo, confirmacao)
        s = self.sessao
        if s.ponte == "ligada" and s.ativo:
            return r
        self._reabrir_vigia = (modo, confirmacao)
        return None

    def armar_pendente(self) -> dict | None:
        if self._armar_depois is None or not self.sessao.ja_tem_dia():
            return None
        modo, confirmacao = self._armar_depois
        self._armar_depois = None
        return self.sessao.ligar(modo, confirmacao)

    def _aquece(self) -> None:
        if self.provedor is None or self.sessao.ja_tem_dia():
            return
        try:
            mids = self.provedor()
        except Exception as e:  # noqa: BLE001
            logging.getLogger(__name__).warning(
                "aquecimento sem historico: %s", _tipo(e))
            return
        if mids:
            self.sessao.aquecer(mids)

__all__ = ["LigarPonta", "PontaDeMercado"]
