from __future__ import annotations

import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, "research"))

from wbl_research.avaliacao import portao as P  # noqa: E402

def _ev(**kw) -> P.Evidencia:
    base = dict(
        n_sessoes=25, n_trades=500, expectancia_r=0.20, desvio_r=1.0,
        tentativas_declaradas=1,
    )
    base.update(kw)
    return P.Evidencia(**base)

def _vetos(ev: P.Evidencia) -> dict[str, str]:
    v = P.avalia(ev, exigir_baseline=False)
    return {x.criterio: x.motivo for x in v.vetos}

def test_portao_usa_serie_por_sessao_quando_disponivel() -> None:
    medias = [1.0 if i % 2 == 0 else -1.0 for i in range(25)]
    ev = _ev(medias_por_sessao=medias, expectancia_r=0.20, desvio_r=0.05)

    v = _vetos(ev)
    assert "significancia" in v, (
        "o portão não vetou: usou o t por trade em vez do por sessão")
    assert "SESSÃO" in v["significancia"].upper(), v["significancia"]

def test_sem_serie_o_portao_avisa_que_a_unidade_e_fragil() -> None:
    ev = _ev(medias_por_sessao=None)
    veredito = P.avalia(ev, exigir_baseline=False)
    assert any("POR TRADE" in o.upper() for o in veredito.observacoes), (
        "o portão usou o t por trade sem avisar que a unidade é frágil")

def test_serie_consistente_passa_na_significancia() -> None:
    medias = [0.25] * 25
    medias = [0.25 + 0.01 * (i % 3) for i in range(25)]
    ev = _ev(medias_por_sessao=medias)
    v = _vetos(ev)
    assert "significancia" not in v, v.get("significancia")

def test_veto_de_significancia_diz_qual_unidade_usou() -> None:
    medias = [1.0 if i % 2 == 0 else -1.0 for i in range(25)]
    ev = _ev(medias_por_sessao=medias, desvio_r=0.05)
    v = _vetos(ev)
    assert "25 pregão" in v.get("significancia", "") or \
           "SESSÃO" in v.get("significancia", ""), v.get("significancia")
