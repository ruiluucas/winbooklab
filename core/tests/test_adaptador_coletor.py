"""O adaptador que deixa a captura falar com a PORTA, não com a SessaoA9.

POR QUE EXISTE (FASE 0, 09/12/2026 — P1)
    `ColetarSnapshot` chamava `empurra_tick`/`empurra_snapshot`/
    `repoe_agressao` — a interface da `SessaoA9`. Isso obrigou a
    `EstrategiaNula` a reimplementar DOIS contratos, e ela derrubou o core
    três vezes no boot.

    O adaptador inverte a dependência sem reescrever o caminho: a captura
    ganha um objeto que fala o legado e delega para a porta.
"""
from __future__ import annotations

import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.estrategias.base import EstrategiaNula  # noqa: E402
from winbookcore.portas.adaptador_coletor import (  # noqa: E402
    AdaptadorParaColetor,
)


class _Espia:
    """Porta que registra o que recebeu."""

    nome = "espia"
    capacidade_execucao = False

    def __init__(self) -> None:
        self.tick: list[tuple] = []
        self.snap: list = []
        self.zerou = 0
        self.passos = 0

    def on_tick(self, ts, preco, volume, lado):
        self.tick.append((ts, preco, volume, lado))

    def on_snapshot(self, snap):
        self.snap.append(snap)

    def passo(self):
        self.passos += 1
        return None

    def estado(self):
        return {"nome": "espia"}

    def zera_dia(self):
        self.zerou += 1


def test_adaptador_traduz_empurra_tick_para_on_tick() -> None:
    e = _Espia()
    a = AdaptadorParaColetor(e)
    a.empurra_tick(1_765_300_000.0, 1, 3.0)
    assert e.tick == [(1_765_300_000.0, 0.0, 3.0, 1)]


def test_adaptador_traduz_snapshot() -> None:
    e = _Espia()
    a = AdaptadorParaColetor(e)
    obj = object()
    a.empurra_snapshot(obj)
    assert e.snap == [obj]


def test_adaptador_delega_passo_e_estado() -> None:
    e = _Espia()
    a = AdaptadorParaColetor(e)
    assert a.passo() is None
    assert e.passos == 1
    assert a.estado() == {"nome": "espia"}


def test_repoe_agressao_existe_para_nao_quebrar_o_chamador() -> None:
    """O coletor chama. Não pode levantar; a decisão é da estratégia."""
    a = AdaptadorParaColetor(_Espia())
    assert a.repoe_agressao() is None


def test_adaptador_recusa_objeto_que_nao_satisfaz_a_porta() -> None:
    """O erro do boot, agora na construção — com a LISTA do que falta."""

    class Quebrada:
        nome = "quebrada"
        capacidade_execucao = True
        on_tick = True          # não-chamável
        on_snapshot = True
        passo = None
        estado = "ligada"       # o erro literal do boot
        zera_dia = True

    with pytest.raises(TypeError) as exc:
        AdaptadorParaColetor(Quebrada())  # type: ignore[arg-type]

    msg = str(exc.value)
    assert "estado" in msg and "on_tick" in msg, msg


def test_estrategia_nula_atravessa_o_adaptador() -> None:
    """A ponta a ponta: a nula satisfaz a porta e o adaptador a aceita."""
    a = AdaptadorParaColetor(EstrategiaNula())
    assert a.nome == "nula"
    a.empurra_tick(1.0, 1, 1.0)
    a.empurra_snapshot(None)
    a.zera_dia()
    assert a.passo() is None
    assert isinstance(a.estado(), dict)
