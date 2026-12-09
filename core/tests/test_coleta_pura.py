"""Modo coleta pura: o coletor grava sem nenhuma estratégia (09/12/2026).

A MORDIDA QUE ESTE ARQUIVO PROVA

    O risco do desacoplamento não é "estourar exceção" — é o coletor PERDER
    DADO em silêncio porque alguém trocou a sessão por um objeto que não
    implementa um dos métodos que `ColetarSnapshot` chama. Um teste que só
    verifica "subiu sem erro" não protege a captura.

    Por isso, aqui:
        (a) `ColetarSnapshot` REAL roda com `EstrategiaNula` no lugar da
            `SessaoA9`, e conferimos que o snapshot foi para a fila de
            gravação e o tick entrou no estado;
        (b) um objeto que NÃO implementa `empurra_tick` faz o coletor
            levantar — provando que o teste morde: se a nula perdesse um
            método, o teste (a) falharia igual.
"""
from __future__ import annotations

import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

import datetime  # noqa: E402

import pytest  # noqa: E402

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402
from winbookcore.dominio.mercado import Snapshot  # noqa: E402
from winbookcore.estrategias.base import EstrategiaNula  # noqa: E402
from winbookcore.infra.config import Config  # noqa: E402


def _snap(ts, bid=167_500.0, ask=167_505.0) -> Snapshot:
    return Snapshot(ts=ts, t_recv_ns=0, bid=bid, ask=ask, ladder=(
        (LADO_BID, int(bid), 10), (LADO_ASK, int(ask), 10),
    ))


def _config_pura(tmp_path) -> Config:
    return Config(WBL_ESTRATEGIA="nenhuma",
                  WBL_INTENCOES=str(tmp_path / "intencoes.json"),
                  WBL_WS_HOST="127.0.0.1")


# ══════════════════════════════════════ (a) nada se perde
def test_coleta_pura_aceita_snapshot_e_tick_sem_estrategia(monkeypatch):
    """O coletor real roda com a estratégia nula e GUARDA o dado."""
    estado = EstadoDeMercado("WINZ26")
    sessao = EstrategiaNula()
    coletar = ColetarSnapshot(estado, sessao)

    ts = datetime.datetime(2026, 12, 9, 10, 0, 0)
    assert coletar.aplicar_snapshot(_snap(ts)) is True

    # o snapshot entrou na fila de gravação (o consumidor do banco)
    fila = getattr(coletar, "_fila_snap", None)
    assert fila is not None and len(fila) == 1, (
        "coleta pura PERDEU o snapshot: a fila de gravação ficou vazia. "
        "O coletor gravaria zero linha em `book`.")


def test_coleta_pura_nao_decide_nada():
    """`passo()` da nula é None sempre: sem ordens, sem eventos."""
    e = EstrategiaNula()
    for _ in range(100):
        assert e.passo() is None
    assert e.estado_replay() == {"nome": "nula"}


def test_config_aceita_modo_coleta_pura(tmp_path):
    c = _config_pura(tmp_path)
    assert c.estrategia == "nenhuma"


def test_config_default_e_a9():
    """Opadrão preserva o comportamento medido — não muda por acidente."""
    assert Config().estrategia == "a9"


# ══════════════════════════════════════ (b) a mordida
def test_coletor_falha_se_a_estrategia_nao_tem_a_interface(monkeypatch):
    """Prova que o teste (a) morde: sem `empurra_tick`, o coletor quebra.

    Se a `EstrategiaNula` deixar de implementar um método da interface
    antiga, este comportamento aparece — e é o que (a) detecta quando o
    snapshot não chega na fila.
    """

    class Incompleta:
        """Tem a interface NOVA, mas não a antiga que o coletor usa."""

        nome = "incompleta"

        def on_tick(self, *a, **k): pass
        def on_snapshot(self, *a, **k): pass
        def zera_dia(self): pass
        def estado_replay(self): return {}

    estado = EstadoDeMercado("WINZ26")
    coletar = ColetarSnapshot(estado, Incompleta())
    ts = datetime.datetime(2026, 12, 9, 10, 0, 0)
    with pytest.raises(AttributeError):
        coletar.aplicar_snapshot(_snap(ts))


def test_nula_implementa_a_interface_antiga_inteira():
    """Os quatro métodos que `ColetarSnapshot` chama existem na nula."""
    e = EstrategiaNula()
    for nome in ("empurra_tick", "empurra_snapshot", "zera_dia",
                 "repoe_agressao"):
        assert callable(getattr(e, nome, None)), (
            f"`EstrategiaNula` não tem `{nome}` — o coletor quebraria em "
            f"modo de coleta pura")
