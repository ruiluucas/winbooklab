"""Virada de pregão: o estado intradiário tem que zerar entre dias.

BUG QUE ESTE ARQUIVO COBRE
    Até 21/11/2026 não havia NENHUMA detecção de virada de dia no core. O
    `mids_dia` é um `deque(maxlen=200_000)` e atravessava a noite inteira:
    o primeiro `passo()` do pregão seguinte calculava zonas e pernadas com o
    preço do dia anterior. Corrupção silenciosa, todo dia, na abertura.

O QUE ESTES TESTES FIXAM
    1. a troca de data limpa `mids`, `ticks` e `agregado`;
    2. a sessão (`mids_dia`, zonas, pernadas, alvo, stop) também é zerada;
    3. o fechamento do dia anterior é preservado em `fechamento_d_anterior`;
    4. o mesmo dia NÃO zera nada (senão o estado apagaria a cada tick);
    5. `trades` não é limpo — é o placar da sessão, não do dia.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402
from winbookcore.dominio.mercado import Snapshot, Tick  # noqa: E402

DIA_D = datetime(2026, 11, 24, 17, 55, 0)      # segunda, 5 min antes do fim
DIA_D1 = datetime(2026, 11, 25, 9, 0, 0)       # terça, abertura


def _snap(ts, mid=170000.0):
    return Snapshot(ts=ts, t_recv_ns=1, bid=mid - 2.5, ask=mid + 2.5,
                    ladder=((LADO_BID, int(mid - 2.5), 10),
                            (LADO_ASK, int(mid + 2.5), 12)))


def _tick(ts, mid=170000.0, lado=1, vol=5.0, ms=1):
    return Tick(ts=ts, symbol="WINZ26", time_msc=ms, bid=mid - 2.5,
                ask=mid + 2.5, last=mid, volume=vol, lado=lado, t_recv_ns=1)


@pytest.fixture
def coletor():
    estado = EstadoDeMercado("WINZ26")
    sessao = SessaoA9("WINZ26")
    return ColetarSnapshot(estado, sessao), estado, sessao


def test_estado_limpa_na_virada_de_dia(coletor):
    col, estado, _ = coletor
    for i in range(5):
        col.aplicar_snapshot(_snap(DIA_D + timedelta(seconds=i), 170000 + i))
    col.aplicar_tick(_tick(DIA_D, 170004))

    assert len(estado.mids) == 5
    assert len(estado.ticks) == 1
    assert estado.agregado, "o agregado do dia precisa ter sido criado"
    assert estado.data_pregao_atual == DIA_D.date()

    col.aplicar_snapshot(_snap(DIA_D1, 169000.0))

    assert estado.data_pregao_atual == DIA_D1.date()
    assert len(estado.mids) == 1, "mids deve começar limpo no dia novo"
    assert estado.mids[0] == pytest.approx(169000.0)
    assert len(estado.ticks) == 0, "a fita do dia anterior não pode vazar"


def test_fechamento_do_dia_anterior_e_preservado(coletor):
    col, estado, _ = coletor
    for i, m in enumerate([170100.0, 170200.0, 170350.0]):
        col.aplicar_snapshot(_snap(DIA_D + timedelta(seconds=i), m))

    col.aplicar_snapshot(_snap(DIA_D1, 169000.0))

    assert estado.fechamento_d_anterior == pytest.approx(170350.0)


def test_sessao_zera_na_virada(coletor):
    col, _, sessao = coletor
    # Semeia a sessão com um dia de mids para gerar zonas/pernadas de verdade.
    mids = [170000.0 + (i % 40) * 5 for i in range(400)]
    sessao.aquecer(mids)
    sessao.passo()
    assert sessao.mids_dia, "pré-condição: a sessão precisa ter dia semeado"

    col.aplicar_snapshot(_snap(DIA_D, 170000.0))
    col.aplicar_snapshot(_snap(DIA_D1, 169000.0))

    assert len(sessao.mids_dia) <= 1, "mids_dia do dia anterior não pode sobrar"
    assert sessao.zonas == []
    assert sessao.pernadas == []
    assert sessao.alvo is None
    assert sessao.stop is None
    assert sessao.sigma is None


def test_mesmo_dia_nao_zera(coletor):
    col, estado, sessao = coletor
    for i in range(3):
        col.aplicar_snapshot(_snap(DIA_D + timedelta(seconds=i), 170000 + i))
    antes = len(estado.mids)

    col.aplicar_snapshot(_snap(DIA_D + timedelta(seconds=10), 170010.0))

    assert len(estado.mids) == antes + 1, "tick do mesmo dia não pode limpar"


def test_trades_sobrevivem_a_virada(coletor):
    col, _, sessao = coletor
    sessao.trades.append({"pnl": 12.5, "motivo": "alvo"})

    col.aplicar_snapshot(_snap(DIA_D, 170000.0))
    col.aplicar_snapshot(_snap(DIA_D1, 169000.0))

    assert len(sessao.trades) == 1, "o placar da sessão não é estado do dia"


def test_tick_tambem_dispara_a_virada(coletor):
    """Sem book chegando, o tick precisa virar o dia sozinho.

    Cenário real: 19/11 o book parou e só a fita continuou. Se a virada
    dependesse só do snapshot, o dia nunca viraria.
    """
    col, estado, _ = coletor
    col.aplicar_tick(_tick(DIA_D, 170000, ms=1))
    col.aplicar_tick(_tick(DIA_D, 170005, ms=2))
    assert len(estado.ticks) == 2

    col.aplicar_tick(_tick(DIA_D1, 169000, ms=3))

    assert estado.data_pregao_atual == DIA_D1.date()
    assert len(estado.ticks) == 1
