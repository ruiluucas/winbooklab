"""Mordida do P0-3 (achado da auditoria independente, FASE 0 de 09/12/2026).

O QUE ESTE TESTE PROVA
    `revisao_intencoes.ao_subir` retorna em `if not pendentes: return []`
    (revisao_intencoes.py:38-39) SEM consultar `positions_get`. Consequência:
    se o processo cair DEPOIS do retcode 10009 e ANTES de `diario.atualizar`,
    existe posição real aberta na corretora, o diário não tem intenção
    pendente, e o core sobe acreditando estar zerado (`posicao=None`).
    A próxima entrada abre uma segunda posição — exposição dobrada, invisível.

POR QUE ELE FALHA HOJE (e DEVE falhar)
    Com o código atual, `posicoes` nunca é chamada quando o diário está limpo.
    O teste afirma o invariante correto: **o boot consulta a corretora sempre
    que há executor com capacidade real, tenha ou não intenção pendente.**

    Provado por mordida: com o código atual 1 failed; com a correção (consultar
    positions_get mesmo sem pendentes) passa.
"""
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
    """Diário limpo: nenhuma intenção pendente (o crash engoliu a escrita)."""

    def pendentes(self) -> list[Any]:
        return []


class _ExecutorComPosicaoOrfa:
    """A corretora TEM posição aberta que o core não conhece."""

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
    """O invariante: diário limpo NÃO significa conta zerada.

    Só a corretora diz se há posição. Retornar antes de perguntar troca
    'não sei' por 'estou zerado' — que é a mentira perigosa.
    """
    ex = _ExecutorComPosicaoOrfa([{"ticket": 777, "symbol": "WINZ26",
                                   "type": 0, "volume": 1.0}])
    app = _App(ex)
    ao_subir(app)

    assert ex.consultas >= 1, (
        "o boot retornou sem consultar positions_get: com diário limpo e "
        "posição órfã na corretora, o core sobe achando que está zerado")


def test_posicao_orfa_sem_pendente_vira_estado_indeterminado() -> None:
    """Achar posição órfã tem de BLOQUEAR, não passar em silêncio."""
    ex = _ExecutorComPosicaoOrfa([{"ticket": 777, "symbol": "WINZ26",
                                   "type": 0, "volume": 1.0}])
    app = _App(ex)
    ao_subir(app)

    assert app.sessao.estado_indeterminado is not None, (
        "posição real órfã detectada e o estado ficou limpo: o operador não "
        "seria avisado e a próxima entrada dobraria a exposição")
