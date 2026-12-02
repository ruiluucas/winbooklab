"""Porta do diário de intenções: o que a aplicação precisa saber.

POR QUE ISTO EXISTE (02/12/2026, P0.1)
    `test_arquitetura.py` proíbe a aplicação de importar `infra` — e a regra
    está certa: a aplicação coordena, não deve conhecer JSON nem disco.

    A aplicação precisa de DUAS operações: registrar a intenção antes do
    envio e gravar o desfecho depois. Isso é um protocolo, não uma classe.

    A implementação real (JSON em disco, escrita atômica) vive em
    `infra/diario_intencoes.py`, que é onde o I/O pertence.
"""
from __future__ import annotations

from typing import Protocol

from .intencao import Intencao


class PortaDiarioIntencoes(Protocol):
    """Persistência das intenções de ordem.

    `registrar` é chamado ANTES do envio — se ele levantar, a ordem NÃO é
    enviada. Perder o sinal é melhor que perder o rastro da ordem.
    """

    def registrar(self, it: Intencao) -> None:
        """Grava a intenção nova."""
        ...

    def atualizar(self, it: Intencao) -> None:
        """Grava o desfecho de uma intenção já registrada."""
        ...

    def pendentes(self) -> list[Intencao]:
        """Intenções sem desfecho conhecido (o que o boot revisita)."""
        ...
