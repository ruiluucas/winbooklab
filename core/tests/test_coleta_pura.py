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

def test_coleta_pura_aceita_snapshot_e_tick_sem_estrategia(monkeypatch):
    estado = EstadoDeMercado("WINZ26")
    sessao = EstrategiaNula()
    coletar = ColetarSnapshot(estado, sessao)

    ts = datetime.datetime(2026, 12, 9, 10, 0, 0)
    assert coletar.aplicar_snapshot(_snap(ts)) is True

    fila = getattr(coletar, "_fila_snap", None)
    assert fila is not None and len(fila) == 1, (
        "coleta pura PERDEU o snapshot: a fila de gravação ficou vazia. "
        "O coletor gravaria zero linha em `book`.")

def test_coleta_pura_nao_decide_nada():
    e = EstrategiaNula()
    for _ in range(100):
        assert e.passo() is None
    assert e.estado_replay() == {"nome": "nula"}

def test_config_aceita_modo_coleta_pura(tmp_path):
    c = _config_pura(tmp_path)
    assert c.estrategia == "nenhuma"

def test_config_default_e_a9():
    assert Config().estrategia == "a9"

def test_coletor_falha_se_a_estrategia_nao_tem_a_interface(monkeypatch):

    class Incompleta:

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
    e = EstrategiaNula()
    for nome in ("empurra_tick", "empurra_snapshot", "zera_dia",
                 "repoe_agressao"):
        assert callable(getattr(e, nome, None)), (
            f"`EstrategiaNula` não tem `{nome}` — o coletor quebraria em "
            f"modo de coleta pura")

ATRIBUTOS_DO_BOOT = ("ativo", "ponte", "ponte_erro",
                     "capacidade_execucao", "alvo", "stop", "trades")
METODOS_DO_BOOT = ("ligar", "valida_modo", "tem_pedido", "agressao",
                   "volume_agressao", "aquecer", "ja_tem_dia", "estado")

def test_estado_devolve_dict_do_contrato_do_ws():
    e = EstrategiaNula()
    d = e.estado()
    assert isinstance(d, dict)
    exigidos = ("alvo", "ativo", "modo", "pernadas", "posicao", "sigma",
                "stats", "stop", "trades", "zonas")
    for campo in exigidos:
        assert campo in d, (
            f"campo `{campo}` ausente: `montar_estado` faz "
            f"estado_a9[\"{campo}\"] e o push do WS cai com KeyError")
    assert d["ativo"] is False
    assert d["modo"] == "paper"
    assert d["posicao"] is None

def test_nenhum_atributo_sombra_um_metodo():
    e = EstrategiaNula()
    for nome in METODOS_DO_BOOT:
        assert callable(getattr(e, nome, None)), (
            f"`{nome}` deveria ser chamável (método), mas não é — o core "
            f"cairia com 'object is not callable'")

@pytest.mark.parametrize("nome", ATRIBUTOS_DO_BOOT)
def test_nula_tem_atributo_do_boot(nome):
    e = EstrategiaNula()
    assert hasattr(e, nome), (
        f"`EstrategiaNula` não tem `{nome}` — o core quebra no boot em "
        f"coleta pura")

@pytest.mark.parametrize("nome", METODOS_DO_BOOT)
def test_nula_tem_metodo_do_boot(nome):
    e = EstrategiaNula()
    assert callable(getattr(e, nome, None)), (
        f"`EstrategiaNula` não tem `{nome}` — o core quebra no boot")

def test_nula_nunca_liga_a_ponta():
    e = EstrategiaNula()
    assert e.ativo is False
    assert e.ponte == "desligada"
    r = e.ligar("real", "CONFIRMO")
    assert e.ativo is False, (
        "coleta pura NÃO pode ficar ativa: nenhuma ordem deve ser enviada")
    assert e.tem_pedido() is False

def test_ligar_devolve_dict_como_o_ligar_ponta_espera():
    e = EstrategiaNula()
    r = e.ligar("paper")
    assert isinstance(r, dict), (
        f"`ligar` devolveu {type(r).__name__}; `ligar_ponta` precisa de dict")
    assert "ok" in r and "msg" in r
    assert r["modo"] == "paper"
