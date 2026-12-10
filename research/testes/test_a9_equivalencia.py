import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.dominio_compat import _raiz_do_repo, parametros  # noqa: E402

ENV = "WBL_RESEARCH_DSN"

def _carrega_fatia(n_mids: int = 6_000):
    import json
    from datetime import datetime, timedelta, timezone

    from wbl_research.mercado.replay import EventoBook, EventoTick

    caminho = os.path.join(_raiz_do_repo(), "core", "tests", "fixtures",
                           "mids_dia_completo.json")
    mids = json.load(open(caminho))["mids"][:n_mids]
    t0 = datetime(2026, 11, 18, 10, 0, tzinfo=timezone(timedelta(hours=-3)))

    book, ticks = [], []
    anterior = None
    for i, m in enumerate(mids):
        ts = t0 + timedelta(milliseconds=100 * i)
        book.append(EventoBook(ts=ts, bid=float(m) - 2.5, ask=float(m) + 2.5,
                               ladder=((2, int(m) - 2, 10), (1, int(m) + 3, 10))))
        if anterior is not None:
            lado = 1 if m >= anterior else -1
            for k in range(4):
                lado_k = lado if k < 3 else -lado
                ticks.append(EventoTick(
                    ts=ts + timedelta(milliseconds=20 * k),
                    time_msc=int(i * 100 + 20 * k),
                    bid=float(m) - 2.5, ask=float(m) + 2.5,
                    last=float(m) + (2.5 if lado_k > 0 else -2.5),
                    volume=1.0, lado=lado_k))
        anterior = m
    return {"sessao_id": "2026-11-18", "book": book, "ticks": ticks, "sha": "fatia"}

def _trades(estrategia, dados) -> list[tuple]:
    from wbl_research.execucao.simulador import PerfilDeExecucao
    from wbl_research.runner import RunnerDeExecucao
    r = RunnerDeExecucao(PerfilDeExecucao()).roda(estrategia, dados)
    return [(t.sessao_id, t.ordem_na_sessao, t.pontos_liquidos, t.risco_pts)
            for t in r.trades]

def test_modo_rapido_produz_exatamente_os_mesmos_trades():
    from wbl_research.estrategias.a9 import EstrategiaA9

    dados = {"2026-11-18": _carrega_fatia()}

    lento = EstrategiaA9(rapido=False)
    rapido = EstrategiaA9(rapido=True)
    t_lento = _trades(lento, dados)
    t_rapido = _trades(rapido, dados)

    assert t_lento == t_rapido, (
        f"modo rápido divergiu:\n  lento : {t_lento}\n  rápido: {t_rapido}")
    assert t_lento, (
        "a fatia não gerou trade: equivalência entre dois vazios não prova "
        "nada. Ajuste a fita sintética de `_carrega_fatia`.")

def test_janelas_e_percentis_iguais_ao_final():
    from wbl_research.estrategias.a9 import EstrategiaA9

    dados = {"2026-11-18": _carrega_fatia()}

    lento = EstrategiaA9(rapido=False)
    rapido = EstrategiaA9(rapido=True)
    _trades(lento, dados)
    _trades(rapido, dados)

    a, b = lento._sessao, rapido._sessao
    assert a.zonas == b.zonas, f"zonas: {a.zonas} vs {b.zonas}"
    assert a.pernadas == b.pernadas
    assert a.alvo == b.alvo
    assert a.stop == b.stop
    assert a.sigma == b.sigma
