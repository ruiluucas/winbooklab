from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.decidir_entrada import DecidirEntrada  # noqa: E402
from winbookcore.dominio.mercado import ResultadoOrdem  # noqa: E402

class ExecutorEspiao:

    def __init__(self, ok: bool = True) -> None:
        self.chamadas: list[tuple[str, int, float]] = []
        self._ok = ok

    def enviar(self, etapa: str, direcao: int, volume: float,
               preco: float, symbol: str) -> ResultadoOrdem:
        self.chamadas.append((etapa, direcao, preco))
        return ResultadoOrdem(etapa, self._ok,
                              None if self._ok else "recusada no teste")

class SessaoFalsa:

    simbolo = "WINZ26"
    ultimo_erro = None

@pytest.mark.parametrize("direcao_posicao", [+1, -1])
def test_saida_inverte_a_direcao(direcao_posicao: int):
    espiao = ExecutorEspiao()
    d = DecidirEntrada(sessao=SessaoFalsa(), executor=espiao)

    evento_saida = {
        "evento": "saida",
        "direcao": direcao_posicao,
        "saida": 100000.0,
    }
    d._aplica_ordem(evento_saida)

    assert len(espiao.chamadas) == 1
    etapa, direcao_enviada, _ = espiao.chamadas[0]
    assert etapa == "saida"
    assert direcao_enviada == -direcao_posicao, (
        f"posição em {direcao_posicao:+d} fechou enviando {direcao_enviada:+d}. "
        f"Fechar tem que INVERTER: esperado {-direcao_posicao:+d}. "
        f"Com {direcao_enviada:+d} o sistema dobra a exposição em vez de zerar.")

def test_entrada_mantem_a_direcao():
    espiao = ExecutorEspiao()
    d = DecidirEntrada(sessao=SessaoFalsa(), executor=espiao)

    d._aplica_ordem({"evento": "entrada", "direcao": +1, "entrada": 100000.0})

    etapa, direcao_enviada, _ = espiao.chamadas[0]
    assert etapa == "entrada"
    assert direcao_enviada == +1
