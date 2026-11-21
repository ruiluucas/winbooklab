"""Integração do motor de microestrutura: estado, virada de dia, WS e custo.

O QUE ESTÁ FIXADO
    - `EstadoDeMercado` alimenta o motor a cada tick e snapshot;
    - a virada de dia arquiva `perfil_d1` ANTES de zerar;
    - o payload do WS tem a chave `microestrutura` com todos os campos;
    - o custo por evento continua sub-milissegundo (este teste MEDE).
"""
from __future__ import annotations

import os
import sys
import time
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.publicar_estado import montar_estado  # noqa: E402
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402
from winbookcore.dominio.mercado import Snapshot, Tick  # noqa: E402

D0 = datetime(2026, 11, 24, 10, 0, 0)
D1 = datetime(2026, 11, 25, 10, 0, 0)
CAMPOS = {
    "poc", "vah", "val", "delta_total", "poc_d1", "vah_d1", "val_d1",
    "poc_d1_virgem", "microprice", "book_skew", "ofi_1s", "ofi_5s",
    "absorcao", "exaustao",
}


def _tick(ts, preco, vol=10.0, lado=+1, ms=1):
    return Tick(ts=ts, symbol="WINZ26", time_msc=ms, bid=preco - 2.5,
                ask=preco + 2.5, last=preco, volume=vol, lado=lado, t_recv_ns=1)


def _snap(ts, bid=170_000.0, ask=170_005.0, qb=50, qa=50):
    return Snapshot(ts=ts, t_recv_ns=1, bid=float(bid), ask=float(ask),
                    ladder=((LADO_BID, int(bid), qb), (LADO_ASK, int(ask), qa)))


def _coletor():
    e = EstadoDeMercado("WINZ26")
    return ColetarSnapshot(e, SessaoA9("WINZ26")), e


# ------------------------------------------------- integração
def test_tick_alimenta_o_perfil():
    col, estado = _coletor()
    for i in range(10):
        col.aplicar_tick(_tick(D0 + timedelta(seconds=i), 170_000.0, 5.0, +1, i))
    r = estado.micro.leitura()
    assert r.poc == 170_000.0
    assert r.delta_total == pytest.approx(50.0)
    assert r.vah == r.val == 170_000.0


def test_snapshot_alimenta_microprice_e_skew():
    col, estado = _coletor()
    col.aplicar_snapshot(_snap(D0, qb=75, qa=25))
    r = estado.micro.leitura()
    assert r.microprice is not None
    assert r.book_skew == pytest.approx((75 - 25) / 100)


def test_ofi_aparece_apos_dois_snapshots():
    col, estado = _coletor()
    col.aplicar_snapshot(_snap(D0, qb=50, qa=50))
    col.aplicar_snapshot(_snap(D0 + timedelta(seconds=1), qb=90, qa=50))
    r = estado.micro.leitura()
    assert r.ofi_1s == pytest.approx(40.0), "bid cresceu no mesmo preço"


def test_virada_de_dia_arquiva_perfil_d1():
    col, estado = _coletor()
    for i in range(10):
        col.aplicar_tick(_tick(D0 + timedelta(seconds=i), 170_000.0, 10.0, +1, i))
    antes = estado.micro.leitura()
    assert antes.poc == 170_000.0

    col.aplicar_tick(_tick(D1, 169_000.0, 10.0, +1, 999))

    depois = estado.micro.leitura()
    assert depois.poc_d1 == 170_000.0, "D-1 é o POC da sessão encerrada"
    assert depois.poc_d1_virgem is False
    assert depois.poc == 169_000.0, "sessão nova começa do zero"
    assert depois.delta_total == pytest.approx(10.0)


def test_leilao_nao_contamina_microprice():
    col, estado = _coletor()
    leilao = Snapshot(ts=D0, t_recv_ns=1, bid=170_000.0, ask=170_000.0,
                      ladder=((LADO_BID, 170_000, 50), (LADO_ASK, 170_000, 50)))
    col.aplicar_snapshot(leilao)
    r = estado.micro.leitura()
    assert r.microprice is None
    assert r.book_skew is None
    assert r.ofi_1s == 0.0


# ------------------------------------------------------- payload WS
def test_payload_tem_a_chave_microestrutura():
    col, estado = _coletor()
    col.aplicar_tick(_tick(D0, 170_000.0))
    col.aplicar_snapshot(_snap(D0))
    e = SessaoA9("WINZ26").estado()
    payload = montar_estado(
        estado.snapshot, e, (0, 0), {}, {},
        microestrutura=estado.micro.leitura().como_dict())

    assert "microestrutura" in payload
    m = payload["microestrutura"]
    faltando = CAMPOS - set(m)
    assert not faltando, f"campos faltando no payload: {faltando}"
    assert m["poc"] == 170_000.0


def test_payload_sem_motor_nao_quebra():
    e = SessaoA9("WINZ26").estado()
    payload = montar_estado(None, e, (0, 0), {}, {})
    assert "microestrutura" in payload
    assert payload["microestrutura"] is None


def test_payload_serializa_em_json():
    """O WS manda JSON: nada de NaN, Decimal ou objeto."""
    import json
    col, estado = _coletor()
    col.aplicar_tick(_tick(D0, 170_000.0))
    col.aplicar_snapshot(_snap(D0))
    e = SessaoA9("WINZ26").estado()
    payload = montar_estado(estado.snapshot, e, (0, 0), {}, {},
                            microestrutura=estado.micro.leitura().como_dict())
    texto = json.dumps(payload)
    assert '"microestrutura"' in texto


# ------------------------------------------------------------ custo
def test_custo_por_tick_abaixo_de_1ms():
    """MEDIÇÃO, não estimativa: 20 mil ticks cronometrados."""
    col, estado = _coletor()
    n = 20_000
    ticks = [_tick(D0 + timedelta(milliseconds=i), 170_000.0 + (i % 40) * 5,
                   1.0, 1 if i % 2 else -1, i) for i in range(n)]
    # aquecimento (cache frio não é o caso do coletor)
    for t in ticks[:500]:
        col.aplicar_tick(t)
    ini = time.perf_counter()
    for t in ticks:
        estado.micro.empurra_tick(t)
    dur = time.perf_counter() - ini
    por_tick_us = dur / n * 1e6
    print(f"\n[micro] tick: {por_tick_us:.2f} us  ({n} eventos, {dur:.3f} s)")
    assert por_tick_us < 1000, f"{por_tick_us:.1f} us por tick (limite 1 ms)"


def test_custo_por_snapshot_abaixo_de_1ms():
    col, estado = _coletor()
    n = 5_000
    snaps = [_snap(D0 + timedelta(milliseconds=i), 170_000.0 + (i % 20) * 5,
                   170_005.0 + (i % 20) * 5, 40 + i % 30, 50 + i % 20)
             for i in range(n)]
    for t in snaps[:200]:
        estado.micro.empurra_snapshot(t)
    ini = time.perf_counter()
    for s in snaps:
        estado.micro.empurra_snapshot(s)
    dur = time.perf_counter() - ini
    por_snap_us = dur / n * 1e6
    print(f"\n[micro] snapshot: {por_snap_us:.2f} us  ({n} eventos, {dur:.3f} s)")
    assert por_snap_us < 1000, f"{por_snap_us:.1f} us por snapshot (limite 1 ms)"


def test_resumo_nao_recalcula_sem_mudanca():
    """Cache do `resumo()`: consultar duas vezes sem tick novo é barato."""
    col, estado = _coletor()
    for i in range(500):
        col.aplicar_tick(_tick(D0 + timedelta(milliseconds=i),
                               170_000.0 + (i % 40) * 5, 1.0, 1, i))
    ini = time.perf_counter()
    for _ in range(1000):
        estado.micro.leitura()
    dur = time.perf_counter() - ini
    print(f"\n[micro] leitura(): {dur / 1000 * 1e6:.2f} us por chamada")
    assert dur / 1000 < 0.001
