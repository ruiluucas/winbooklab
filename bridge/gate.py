"""Serialização de acesso ao MT5: um lock global com posse por thread.

O MT5 não é thread-safe. Duas chamadas simultâneas na DLL travam o terminal
ou devolvem dado errado. Este módulo garante que só uma thread entra por vez,
com três propriedades que o lock cru não dá:

- **reentrância**: a mesma thread que já tem a posse pode entrar de novo.
- **prioridade curta**: chamadas rápidas (leitura) furam a fila de trabalhos
  longos (histórico), para não ficarem presas atrás de uma varredura.
- **preclusão**: se o dono está com o lock há mais de `PRECLUSAO_S` e um
  trabalho pede a vez, o dono é precluído — o trabalho desiste em vez de
  travar o servidor inteiro.

Prefixo `_` nos nomes internos: são detalhe de implementação, não contrato.
"""
from __future__ import annotations

import collections
import threading
import time

TETO_ESPERA_S = 5.0
TETO_TRABALHO_S = 40.0
PRECLUSAO_S = 1.0

_MUTEX = threading.Lock()
_COND = threading.Condition(_MUTEX)
_EM_USO = False
_TRABALHOS: collections.deque = collections.deque()
_CURTAS_EM_ESPERA = 0
_DONO: dict[int, int] = {}
_POSSE_INI: dict[int, float] = {}
_PRECLUSO: dict[int, float] = {}
_ATIVO = [False]
_DONO_NOME: dict[int, str] = {}

def _stamp() -> str:
    """Timestamp HH:MM:SS.mmm para o log do gate."""
    import datetime as dt
    return dt.datetime.now().strftime("%H:%M:%S.%f")[:-3]


def _marca_dono(ident: int, nome: str) -> None:
    _DONO_NOME[ident] = nome


def _dono_atual() -> tuple[str, float]:
    """Nome do dono do lock e ha quantos segundos ele segura."""
    dono = next(iter(_DONO), None)
    if dono is None:
        return "-", 0.0
    posse = time.perf_counter() - _POSSE_INI.get(dono, time.perf_counter())
    return _DONO_NOME.get(dono, "?"), posse


def _log_precluido(nome: str, dono: int, posse: float) -> None:
    dn = _DONO_NOME.get(dono, "?")
    print(f"{_stamp()} >>> MT5 ocupado: {nome} precluido "
          f"(dono {dn} ha {posse:.1f}s)", flush=True)


def _log_desistiu(nome: str, limite: float) -> None:
    dn, posse = _dono_atual()
    print(f"{_stamp()} >>> MT5 ocupado: {nome} desistiu em "
          f"{limite:.1f}s (dono {dn} ha {posse:.1f}s)", flush=True)


_ESPERAS = [0, 0]


class Gate:
    """Serializa o acesso ao MT5 entre threads."""

    def __init__(self) -> None:
        self.teto_espera_s = TETO_ESPERA_S
        self.teto_trabalho_s = TETO_TRABALHO_S
        self.preclusao_s = PRECLUSAO_S

    @property
    def ativo(self) -> bool:
        return _ATIVO[0]

    def ligar(self) -> None:
        _ATIVO[0] = True

    def desligar(self) -> None:
        _ATIVO[0] = False

    def _concede(self, eu: int, nome: str = "") -> None:
        global _EM_USO
        _EM_USO = True
        _DONO[eu] = 1
        _POSSE_INI[eu] = time.perf_counter()
        _PRECLUSO.pop(eu, None)
        _ESPERAS[0] += 1
        if nome:
            _marca_dono(eu, nome)

    def soltar(self) -> None:
        global _EM_USO
        eu = threading.get_ident()
        with _MUTEX:
            n = _DONO.get(eu)
            if not n:
                return
            if n > 1:
                _DONO[eu] = n - 1
                return
            del _DONO[eu]
            _POSSE_INI.pop(eu, None)
            _PRECLUSO.pop(eu, None)
            _DONO_NOME.pop(eu, None)
            _EM_USO = False
            _COND.notify_all()

    def obter(self, teto: float, nome: str,  # noqa: PLR0912 — gate unico
              trabalho: bool = False) -> bool:
        global _CURTAS_EM_ESPERA

        eu = threading.get_ident()
        if eu in _DONO:
            _DONO[eu] += 1
            return True

        limite = max(0.0, float(teto))
        with _MUTEX:
            if not _EM_USO and not (trabalho and _CURTAS_EM_ESPERA):
                self._concede(eu, nome)
                return True

            if trabalho and _DONO:
                dono = next(iter(_DONO))
                posse = time.perf_counter() - _POSSE_INI.get(dono, time.perf_counter())
                if posse > self.preclusao_s:
                    _PRECLUSO[dono] = time.perf_counter()
                    _ESPERAS[1] += 1
                    _log_precluido(nome, dono, posse)
                    return False

            tag = object()
            if trabalho:
                _TRABALHOS.append(tag)
            else:
                _CURTAS_EM_ESPERA += 1

            prazo = time.perf_counter() + limite
            concedido = False
            try:
                while True:
                    restante = prazo - time.perf_counter()
                    if restante <= 0:
                        break
                    if not _EM_USO:
                        if trabalho:
                            if (not _CURTAS_EM_ESPERA and _TRABALHOS
                                    and _TRABALHOS[0] is tag):
                                self._concede(eu, nome)
                                concedido = True
                                return True
                        else:
                            self._concede(eu, nome)
                            concedido = True
                            return True
                    _COND.wait(min(restante, 0.05))
            finally:
                if trabalho:
                    try:
                        _TRABALHOS.remove(tag)
                    except ValueError:
                        pass
                else:
                    _CURTAS_EM_ESPERA = max(0, _CURTAS_EM_ESPERA - 1)
                if not concedido:
                    _ESPERAS[1] += 1
                    _log_desistiu(nome, limite)
                _COND.notify_all()
        return False

    def contadores(self) -> dict:
        return {"concedidas": _ESPERAS[0], "recusadas": _ESPERAS[1]}


gate = Gate()


def serializado(teto_attr: str = "teto_espera_s"):
    """Decorator: executa o método com a posse do gate.

    `teto_attr` é o nome do atributo em `gate` que define o tempo máximo de
    espera. Nomes contendo "trabalho" marcam a chamada como trabalho longo.
    """

    def _decora(fn):
        import functools

        trabalho = "trabalho" in teto_attr

        @functools.wraps(fn)
        def _envolve(self, *args, **kwargs):
            if not gate.ativo:
                return fn(self, *args, **kwargs)
            teto = float(getattr(gate, teto_attr))
            if not gate.obter(teto, fn.__name__, trabalho=trabalho):
                from .erros import plano_ocupado

                return plano_ocupado(fn.__name__, teto)
            try:
                return fn(self, *args, **kwargs)
            finally:
                gate.soltar()

        return _envolve

    return _decora
