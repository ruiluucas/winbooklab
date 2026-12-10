from __future__ import annotations

import os
import sys
from typing import Any

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.infra.revisao_intencoes import (  # noqa: E402
    _revisa_intencoes_pendentes as ao_subir,
)

class _DiarioVazio:

    def pendentes(self) -> list[Any]:
        return []

class _ExecutorComPosicaoOrfa:

    def __init__(self, abertas: list[dict] | None) -> None:
        self._abertas = abertas
        self.consultas = 0

    def posicoes(self) -> list[dict]:
        self.consultas += 1
        if self._abertas is None:
            raise RuntimeError("ponte fora")
        return self._abertas

class _Sessao:
    def __init__(self) -> None:
        self.posicao = None
        self.estado_indeterminado = None
        self.ultimo_erro = None

class _App:
    def __init__(self, executor) -> None:
        self.decidir = type("D", (), {})()
        self.decidir.diario = _DiarioVazio()
        self.decidir.executor = executor
        self.sessao = _Sessao()

def test_boot_consulta_a_corretora_mesmo_sem_intencao_pendente() -> None:
    ex = _ExecutorComPosicaoOrfa([{"ticket": 777, "symbol": "WINZ26",
                                   "type": 0, "volume": 1.0}])
    app = _App(ex)
    ao_subir(app)

    assert ex.consultas >= 1, (
        "o boot retornou sem consultar positions_get: com diário limpo e "
        "posição órfã na corretora, o core sobe achando que está zerado")

def test_posicao_orfa_sem_pendente_vira_estado_indeterminado() -> None:
    ex = _ExecutorComPosicaoOrfa([{"ticket": 777, "symbol": "WINZ26",
                                   "type": 0, "volume": 1.0}])
    app = _App(ex)
    ao_subir(app)

    assert app.sessao.estado_indeterminado is not None, (
        "posição real órfã detectada e o estado ficou limpo: o operador não "
        "seria avisado e a próxima entrada dobraria a exposição")
