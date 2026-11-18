"""`winbookcore.coletor` — nome antigo, comportamento novo.

O módulo achatado `coletor.py` foi removido: ele era uma cópia morta (ninguém
o importava) das mesmas `ThreadBook`/`ThreadTick` que já rodavam em
`compat/coletor.py`. Manter duas cópias da mesma thread é convidar um conserto
a ser aplicado só em uma delas.

Este arquivo existe para `from winbookcore.coletor import Coletor` continuar
funcionando. A implementação está em `adaptadores/coletor.py`.
"""
from __future__ import annotations

from .compat.coletor import (  # noqa: F401 — reexport
    LADO_ASK, LADO_BID, ColetarSnapshot, Coletor, EstadoDeMercado, Snapshot,
    ThreadBook, ThreadTick, lado_inferido,
)

__all__ = ["Coletor", "ThreadBook", "ThreadTick", "EstadoDeMercado",
           "ColetarSnapshot", "Snapshot", "Tick", "lado_inferido",
           "LADO_BID", "LADO_ASK"]

# `Tick` também é reexportado; fica fora da lista acima por clareza do diff.
from .compat.coletor import Tick  # noqa: F401,E402
