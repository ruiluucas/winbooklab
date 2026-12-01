"""A ordem de SAÍDA tem que ir na direção oposta à posição.

O BUG (auditoria 02/12/2026, achado #1 — crítico)
    `sessao.py` monta o evento de saída com `"direcao": p["direcao"]`, que é a
    direção da POSIÇÃO aberta. `decidir_entrada._aplica_ordem` repassa esse
    campo para `executor.enviar()`, e `mt5_cliente.envia_ordem` traduz
    `+1 -> ORDER_TYPE_BUY` sem saber se é entrada ou saída.

    Consequência: fechar uma posição comprada envia OUTRA COMPRA. Fechar uma
    vendida envia OUTRA VENDA. A exposição dobra em vez de encerrar, sem erro
    e sem log — porque `retcode 10009` confirma a ordem errada normalmente.

POR QUE O TESTE ANTIGO NÃO PEGAVA
    `test_aplicacao.py` verifica que `enviar()` foi CHAMADO para a etapa
    "saida". Não verifica com qual direção. Um dublê que registra a chamada
    inteira resolve isso — é o que este arquivo faz.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.decidir_entrada import DecidirEntrada  # noqa: E402
from winbookcore.dominio.mercado import ResultadoOrdem  # noqa: E402


class ExecutorEspiao:
    """Registra (etapa, direcao, preco) de cada ordem enviada."""

    def __init__(self, ok: bool = True) -> None:
        self.chamadas: list[tuple[str, int, float]] = []
        self._ok = ok

    def enviar(self, etapa: str, direcao: int, volume: float,
               preco: float, symbol: str) -> ResultadoOrdem:
        self.chamadas.append((etapa, direcao, preco))
        return ResultadoOrdem(etapa, self._ok,
                              None if self._ok else "recusada no teste")


class SessaoFalsa:
    """O mínimo que `DecidirEntrada` toca da sessão."""

    simbolo = "WINZ26"
    ultimo_erro = None


@pytest.mark.parametrize("direcao_posicao", [+1, -1])
def test_saida_inverte_a_direcao(direcao_posicao: int):
    """Saída de comprado (+1) envia -1 (SELL); de vendido (-1) envia +1 (BUY)."""
    espiao = ExecutorEspiao()
    d = DecidirEntrada(sessao=SessaoFalsa(), executor=espiao)

    evento_saida = {
        "evento": "saida",
        "direcao": direcao_posicao,   # <- direção da POSIÇÃO, como o bug faz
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
    """CONTROLE POSITIVO: entrada NÃO inverte. Se este falhar, a correção
    virou inversão geral e abriu o sinal na direção contrária."""
    espiao = ExecutorEspiao()
    d = DecidirEntrada(sessao=SessaoFalsa(), executor=espiao)

    d._aplica_ordem({"evento": "entrada", "direcao": +1, "entrada": 100000.0})

    etapa, direcao_enviada, _ = espiao.chamadas[0]
    assert etapa == "entrada"
    assert direcao_enviada == +1
