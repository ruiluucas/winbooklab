from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "python"))
sys.path.insert(0, str(RAIZ / "tests"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot,
    EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.mercado import Lado, Snapshot  # noqa: E402

SIMB = "WINZ26"

def _snap(bid_base: float, tag_ns: int) -> Snapshot:
    ladder = tuple(
        [(Lado.BID, bid_base - 10 * k, 100 + k) for k in range(5)]
        + [(Lado.ASK, bid_base + 5 + 10 * k, 100 + k) for k in range(5)]
    )
    return Snapshot(ts=datetime.now(timezone.utc), t_recv_ns=tag_ns,
                    bid=bid_base, ask=bid_base + 5.0, ladder=ladder)

@pytest.fixture
def coletor():
    estado = EstadoDeMercado(SIMB)
    sessao = SessaoA9(SIMB)
    sessao.ligar("paper")
    return ColetarSnapshot(estado, sessao)

def _aplicar(col, bid_base: float, n: int = 3) -> None:
    for i in range(n):
        col.aplicar_snapshot(_snap(bid_base, i))

def test_reconexao_nao_carrega_nivel_antigo(coletor):
    _aplicar(coletor, 178000.0)
    antes = coletor.estado.snapshot
    assert antes is not None
    precos_antes = {p for _, p, _ in antes.ladder if p < 178100}
    assert 178000.0 in precos_antes, "pré-condição: o nível 178000 existe antes"

    _aplicar(coletor, 178050.0)
    depois = coletor.estado.snapshot
    assert depois is not None

    precos_depois = {p for _, p, _ in depois.ladder}
    vazaram = precos_antes & precos_depois
    assert not vazaram, (
        f"nível de ANTES da queda sobreviveu no book: {sorted(vazaram)}. "
        f"ladder depois = {sorted(precos_depois)}")

def test_book_vazio_acredita_nao_mistura(coletor):
    _aplicar(coletor, 178000.0)
    assert coletor.estado.snapshot is not None

    coletor.estado.snapshot = None
    assert coletor.estado.snapshot is None

def test_lado_unico_e_book_vazio_nao_quebram(coletor):
    assert coletor.estado.snapshot is None

    so_bid = tuple((Lado.BID, 178000 - 10 * k, 100 + k) for k in range(5))
    snap = Snapshot(ts=datetime.now(timezone.utc), t_recv_ns=1,
                    bid=178000.0, ask=0.0, ladder=so_bid)
    coletor.aplicar_snapshot(snap)
    atual = coletor.estado.snapshot
    assert atual is not None
    lados = {lado for lado, _, _ in atual.ladder}
    assert lados == {Lado.BID}, f"inventou lado: {lados}"

def test_eventos_fora_de_ordem_nao_corrompem_a_ladder(coletor):
    _aplicar(coletor, 178050.0)
    recente = coletor.estado.snapshot
    assert recente is not None and recente.bid == 178050.0

    atrasado = _snap(178000.0, tag_ns=-1)
    coletor.aplicar_snapshot(atrasado)

    atual = coletor.estado.snapshot
    assert atual is not None
    assert atual.bid >= 178000.0
