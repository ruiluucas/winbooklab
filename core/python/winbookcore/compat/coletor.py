"""`winbookcore.coletor` — fachada mantida por compatibilidade.

O QUE SAIU DAQUI
    As threads (`ThreadBook`, `ThreadTick`) e o `Coletor` mudaram para
    `adaptadores/coletor.py`: thread é detalhe de execução, e o composition
    root (`infra/wiring.py`) passou a ser o único que os constrói.

    Os nomes de entidade (`Snapshot`, `Tick`, `lado_inferido`) continuam
    reexportados porque os testes antigos e a ponte falsa os importam daqui.

NÃO ADICIONE LÓGICA LÁ
    Este módulo só reexporta. Comportamento pertence à camada real.
"""
from __future__ import annotations

from ..adaptadores.coletor import Coletor, ThreadBook, ThreadTick
from ..aplicacao.coletar_snapshot import (  # noqa: F401 — reexport
    ColetarSnapshot, EstadoDeMercado, LADO_ASK, LADO_BID, lado_inferido,
)
from ..dominio.mercado import Snapshot, Tick  # noqa: F401 — reexport

__all__ = ["Coletor", "ThreadBook", "ThreadTick", "EstadoDeMercado",
           "ColetarSnapshot", "Snapshot", "Tick", "lado_inferido",
           "LADO_BID", "LADO_ASK"]
