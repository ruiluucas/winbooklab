"""`winbookcore.mt5_cliente` — fachada para o transporte RPyC.

`ClienteMT5` continua sendo o transporte provado. A regra de agressão
(`lado_inferido`) e a validação de book cruzado subiram para o domínio; este
módulo apenas reexporta por compatibilidade.
"""
from __future__ import annotations

from ..dominio.lado import LADO_ASK, LADO_BID, lado_inferido  # noqa: F401
from ..portas.fonte_mercado import ErroDeFonte as ErroPonte  # noqa: F401


def __getattr__(nome):
    from .. import mt5_cliente as _m
    return getattr(_m, nome)


__all__ = ["ErroPonte", "LADO_BID", "LADO_ASK", "lado_inferido"]
