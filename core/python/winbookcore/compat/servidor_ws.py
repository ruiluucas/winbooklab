"""`winbookcore.servidor_ws` — fachada para o servidor WebSocket.

O servidor em si não mudou. O que mudou é que a autorização de modo real
saiu daqui para `aplicacao.tratar_comando` (dono único), e `valida_modo` é
reexportado de lá para não quebrar `test_pipeline.py`.
"""
from __future__ import annotations

from ..aplicacao.tratar_comando import valida_modo  # noqa: F401 — reexport
from ..dominio.parametros import CONFIRMACAO_REAL  # noqa: F401


def _modulo():
    from .. import servidor_ws as _s
    return _s


def __getattr__(nome):
    """`ServidorWS`, `envelope_estado`, `INTERVALO_PUSH`... do módulo real."""
    return getattr(_modulo(), nome)


__all__ = ["valida_modo", "CONFIRMACAO_REAL"]
