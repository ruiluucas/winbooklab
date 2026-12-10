from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    FILA_SNAP_MAX, ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.mercado import Snapshot  # noqa: E402

T0 = 1_763_600_000

def _snap(i: int) -> Snapshot:
    mid = 170_000 + i * 5
    return Snapshot(
        ts=datetime.fromtimestamp(T0 + i * 0.1, timezone.utc),
        t_recv_ns=i, t_ponte_ns=i, t_commit_ns=i,
        bid=float(mid - 2), ask=float(mid + 2),
        ladder=((1, mid + 2, 10), (2, mid - 2, 10)),
    )

@pytest.fixture
def coletar():
    return ColetarSnapshot(EstadoDeMercado("WINZ26"), SessaoA9("WINZ26"))

def test_todos_os_snapshots_ficam_na_fila(coletar):
    for i in range(10):
        coletar.aplicar_snapshot(_snap(i))
    pendentes = coletar.drenar_snapshots()
    assert len(pendentes) == 10, (
        f"fila com {len(pendentes)} de 10 — snapshots sobrescritos antes de "
        f"gravar (bug do heatmap em degraus)")
    assert [p.mid for p in pendentes] == sorted(p.mid for p in pendentes)

def test_drenar_esvazia_a_fila(coletar):
    for i in range(5):
        coletar.aplicar_snapshot(_snap(i))
    assert len(coletar.drenar_snapshots()) == 5
    assert coletar.drenar_snapshots() == []

def test_estado_snapshot_continua_sendo_o_ultimo(coletar):
    for i in range(4):
        coletar.aplicar_snapshot(_snap(i))
    assert coletar.estado.snapshot is not None
    assert coletar.estado.snapshot.mid == float(170_000 + 3 * 5)
    coletar.drenar_snapshots()
    assert coletar.estado.snapshot.mid == float(170_000 + 3 * 5), (
        "drenar não pode apagar o snapshot corrente")

def test_fila_tem_teto(coletar):
    for i in range(FILA_SNAP_MAX + 100):
        coletar.aplicar_snapshot(_snap(i))
    pendentes = coletar.drenar_snapshots()
    assert len(pendentes) <= FILA_SNAP_MAX, (
        f"fila cresceu para {len(pendentes)} — teto de {FILA_SNAP_MAX}")
    assert pendentes[-1].mid == float(170_000 + (FILA_SNAP_MAX + 99) * 5)

def test_arquiva_grava_a_fila_inteira(coletar):
    escritos = []

    class Gravador:
        def gravar_book(self, snap):
            escritos.append(snap.mid)

        def gravar_tick(self, tk):
            pass

        def gravar_agregado(self, a):
            pass

        def estatisticas(self):
            return {}

    from winbookcore.infra.wiring import Aplicacao

    class ColetaFalsa:
        def __init__(self, c):
            self.c = c

        def drenar_snapshots(self):
            return self.c.drenar_snapshots()

        def drenar_agregados(self, _):
            return []

    app = Aplicacao.__new__(Aplicacao)
    app.gravador = Gravador()
    app.coletar = ColetaFalsa(coletar)
    app.estado = coletar.estado

    for i in range(6):
        coletar.aplicar_snapshot(_snap(i))
    app.arquiva()

    assert len(escritos) == 6, (
        f"gravou {len(escritos)} de 6 — é o bug: só o snapshot corrente ia")

def test_arquiva_sem_gravador_nao_quebra(coletar):
    from winbookcore.infra.wiring import Aplicacao

    app = Aplicacao.__new__(Aplicacao)
    app.gravador = None
    app.coletar = coletar
    app.estado = coletar.estado
    app.arquiva()
