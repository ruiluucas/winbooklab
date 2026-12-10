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
    a, b = _tick(), _tick()
    assert a is not b, "instâncias distintas"
    assert a == b, (
        "sem `__eq__` a comparação vira identidade. Qualquer teste que "
        "compare eventos passaria a dar falso em silêncio.")

def test_desigualdade_por_campo():
    for campo, valor in (("bid", 1.0), ("lado", 1), ("volume", 0.0),
                         ("time_msc", 1)):
        assert _tick(**{campo: valor}) != _tick(), f"{campo} não diferencia"

def test_nao_igual_a_outro_tipo():
    assert _tick() != "evento"
    assert _tick() != None  # noqa: E711 — é o caso do teste

def test_repr_mostra_os_campos():
    r = repr(_tick())
    assert "EventoTick(" in r
    assert "179895.0" in r
    assert "lado=-1" in r

def test_slots_impede_atributo_novo():
    t = _tick()
    try:
        t.campo_inventado = 1
    except AttributeError:
        return
    raise AssertionError(
        "aceitou atributo fora de `__slots__` — o ganho de 2,65x vem "
        "justamente de não ter `__dict__`")

def test_campos_preservam_os_valores():
    t = _tick()
    assert t.time_msc == 1796119859010
    assert isinstance(t.time_msc, int)
    assert isinstance(t.bid, float)
    assert t.lado == -1
