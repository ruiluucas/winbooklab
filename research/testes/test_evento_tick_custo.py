"""`EventoTick` sem `@dataclass`: mesma interface, 2,65x mais barato.

O PROBLEMA (medido 02/12/2026)
    Construir 1,5M `EventoTick` de uma sessão custava 4,4 s — mais que o
    `fetchall` inteiro (4,7 s). O profiler apontava a `__init__` do dataclass.

        dataclass gerado          3,72 µs/objeto
        `__slots__` escrito à mão 1,41 µs/objeto   -> 2,65x
        na série de um dia:       5,6 s -> 2,1 s

    A troca só é aceitável se NADA do contrato mudar. O `@dataclass`
    entregava de graça: `__init__`, `__eq__`, `__repr__`. Ao escrever a
    classe à mão, os três passam a ser responsabilidade minha — e o
    `__eq__` é o perigoso, porque sem ele a comparação vira identidade e
    qualquer teste que compare eventos passa a dar FALSO em silêncio em
    vez de estourar.

ESTE TESTE CRAVA OS TRÊS.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wbl_research.mercado.replay import EventoTick  # noqa: E402


def _tick(**kw):
    base = dict(ts=datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc),
                time_msc=1796119859010, bid=179895.0, ask=179900.0,
                last=179895.0, volume=5.0, lado=-1)
    base.update(kw)
    return EventoTick(**base)


def test_igualdade_por_valor():
    """Dois eventos com os mesmos campos são iguais — como no dataclass."""
    a, b = _tick(), _tick()
    assert a is not b, "instâncias distintas"
    assert a == b, (
        "sem `__eq__` a comparação vira identidade. Qualquer teste que "
        "compare eventos passaria a dar falso em silêncio.")


def test_desigualdade_por_campo():
    """Qualquer campo diferente quebra a igualdade — inclusive `lado`."""
    for campo, valor in (("bid", 1.0), ("lado", 1), ("volume", 0.0),
                         ("time_msc", 1)):
        assert _tick(**{campo: valor}) != _tick(), f"{campo} não diferencia"


def test_nao_igual_a_outro_tipo():
    """Comparar com não-EventoTick é False, não exceção."""
    assert _tick() != "evento"
    assert _tick() != None  # noqa: E711 — é o caso do teste


def test_repr_mostra_os_campos():
    """`repr` continua legível — o dataclass dava isso de graça."""
    r = repr(_tick())
    assert "EventoTick(" in r
    assert "179895.0" in r
    assert "lado=-1" in r


def test_slots_impede_atributo_novo():
    """`__slots__` é o que dá o ganho: atributo fora dos campos não existe."""
    t = _tick()
    try:
        t.campo_inventado = 1
    except AttributeError:
        return
    raise AssertionError(
        "aceitou atributo fora de `__slots__` — o ganho de 2,65x vem "
        "justamente de não ter `__dict__`")


def test_campos_preservam_os_valores():
    """Nenhuma conversão no caminho: o que entrou é o que sai."""
    t = _tick()
    assert t.time_msc == 1796119859010
    assert isinstance(t.time_msc, int)
    assert isinstance(t.bid, float)
    assert t.lado == -1
