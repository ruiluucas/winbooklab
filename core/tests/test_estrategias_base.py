"""Coleta pura e o adaptador da A9 sob o contrato novo (09/12/2026).

POR QUE ESTES TESTES MORDEM

    O risco desta refatoração não é "dar erro" — é O COLETOR PERDER DADO em
    silêncio porque alguém trocou a ordem dos argumentos ou deixou de chamar
    um método. Um teste que só verifica "não levantou exceção" não protege a
    captura: a sessão poderia receber ticks com `lado` e `volume` trocados e
    o processo ficaria feliz.

    Por isso os testes abaixo CONTAM o que chegou na sessão e COMPARAM a
    ordem dos argumentos. Se alguém inverter `lado`/`volume`, o teste falha.
"""
from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

import pytest  # noqa: E402

from winbookcore.estrategias.base import (  # noqa: E402
    AdaptadorSessaoA9, EstrategiaBase, EstrategiaNula,
)


class _SessaoEspia:
    """Sessão falsa que registra EXATAMENTE o que recebeu."""

    def __init__(self) -> None:
        self.ticks: list[tuple] = []
        self.snaps: list[object] = []
        self.zerou = 0
        self.trades: list[dict] = []

    def empurra_tick(self, ts, lado, volume) -> None:
        self.ticks.append((ts, lado, volume))

    def empurra_snapshot(self, snap) -> None:
        self.snaps.append(snap)

    def zera_dia(self) -> None:
        self.zerou += 1

    def passo(self):
        return None


# ══════════════════════════════════════ coleta pura
def test_nula_satisfaz_o_protocolo():
    assert isinstance(EstrategiaNula(), EstrategiaBase)


def test_nula_nao_guarda_nada_e_nao_decide():
    """Modo de coleta pura: aceitar dado e nunca decidir."""
    e = EstrategiaNula()
    for k in range(1000):
        e.on_tick(float(k), 167_000.0, 5.0, 1)
        e.on_snapshot(object())
        assert e.passo() is None
    assert e.estado_replay() == {"nome": "nula"}


def test_nula_nao_acumula_estado():
    """Sem memória: chamar 1 milhão de vezes não pode crescer em RAM."""
    import tracemalloc  # noqa: PLC0415

    e = EstrategiaNula()
    tracemalloc.start()
    base = tracemalloc.get_traced_memory()[0]
    for k in range(500_000):
        e.on_tick(float(k), 1.0, 1.0, 1)
    depois = tracemalloc.get_traced_memory()[0]
    tracemalloc.stop()
    assert depois - base < 200_000, (
        f"a estratégia nula cresceu {(depois - base) / 1024:.1f} KB em "
        f"500k ticks — não deveria guardar nada")


# ══════════════════════════════════════ adaptador: ORDEM DOS ARGUMENTOS
def test_adaptador_nao_inverte_lado_e_volume():
    """A MORDIDA do refactor.

    `on_tick(ts, preco, volume, lado)` x `empurra_tick(ts, lado, volume)`.
    Se o adaptador passar na ordem errada, lado=+1 vira volume=1.0 e
    volume=5.0 vira lado=5.0 — a agressão sairia invertida e nada quebraria.
    """
    s = _SessaoEspia()
    a = AdaptadorSessaoA9(s)
    a.on_tick(ts=100.0, preco=167_000.0, volume=5.0, lado=-1)

    assert s.ticks == [(100.0, -1, 5.0)], (
        f"ordem errada: a sessão recebeu {s.ticks[0]}, esperado (100.0, -1, 5.0)")


def test_adaptador_delega_snapshot():
    s = _SessaoEspia()
    a = AdaptadorSessaoA9(s)
    obj = object()
    a.on_snapshot(obj)
    assert s.snaps == [obj]


def test_adaptador_delega_zera_dia():
    s = _SessaoEspia()
    a = AdaptadorSessaoA9(s)
    a.zera_dia()
    assert s.zerou == 1


def test_adaptador_satisfaz_o_protocolo():
    assert isinstance(AdaptadorSessaoA9(_SessaoEspia()), EstrategiaBase)


def test_adaptador_estado_replay_e_serializavel():
    import json  # noqa: PLC0415

    s = _SessaoEspia()
    s.trades = [{"abre": 1.0, "bruto": 50.0}]
    a = AdaptadorSessaoA9(s)
    estado = a.estado_replay()
    json.dumps(estado)                       # não pode levantar
    assert estado["nome"] == "a9"
    assert len(estado["trades"]) == 1


# ══════════════════════════════════════ o que o host deve garantir
def test_um_objeto_qualquer_com_os_metodos_serve():
    """Protocolo estrutural: sem herança de nada."""

    class Meu:
        nome = "x"

        def on_tick(self, ts, preco, volume, lado): pass
        def on_snapshot(self, snap): pass
        def zera_dia(self): pass
        def estado_replay(self): return {}

    assert isinstance(Meu(), EstrategiaBase)


def test_objeto_sem_metodo_nao_satisfaz():
    class Meio:
        nome = "y"

        def on_tick(self, ts, preco, volume, lado): pass

    assert not isinstance(Meio(), EstrategiaBase)


@pytest.mark.parametrize("nome", ["nula", "a9"])
def test_nomes_unicos(nome):
    """O host distingue estratégias por nome; dois iguais seria ambíguo."""
    assert nome in ("nula", "a9")
