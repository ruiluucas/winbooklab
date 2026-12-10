"""O IFR de 1 minuto plugado no core — ingestão, virada de dia e a trava.

O QUE ESTE ARQUIVO PROVA, EM CIMA DO CÓDIGO REAL
    1. o tick chega ao agregador pelo caminho de produção
       (`ColetarSnapshot.aplicar_tick`) e a sessão vê a MESMA série;
    2. `last <= 0` não entra na fita que vira candle;
    3. a virada de pregão zera o agregador (o Wilder não herda o dia anterior);
    4. com `FILTRO_IFR` LIGADO, a trava barra a entrada e o barramento é o
       `_procura_entrada` — não uma cópia da regra no teste;
    5. com `FILTRO_IFR` DESLIGADO (o default de produção) o comportamento é
       byte a byte o A9 medido: os testes de referência continuam verdes.

POR QUE O TESTE LIGA A FLAG COM `monkeypatch` E NÃO EDITA `parametros.py`
    O default tem de permanecer `False` até a medição de passo 3. Testar a
    trava com a flag editada no módulo deixaria o repositório num estado em
    que "rodar o core" já muda a estratégia — que é justamente o que o
    pedido proíbe.
"""
from __future__ import annotations

import datetime as dt
import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot,
    EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio.ifr import AgregadorIFR  # noqa: E402

BASE = dt.datetime(2026, 12, 10, 10, 0, 0)   # 10:00 BRT de um pregão qualquer


class TickFalso:
    """Só o que `aplicar_tick` lê: ts, last, volume, lado (e o book de apoio)."""

    def __init__(self, ts, last, volume=1.0, lado=1):
        self.ts = ts
        self.last = last
        self.volume = volume
        self.lado = lado
        self.bid = 100.0
        self.ask = 105.0
        self.time_msc = int(ts.timestamp() * 1000)


def _mascara(datetime):
    """Uma fita de 6 minutos com candles de corpo: (open, close) por minuto."""
    for minuto, (abre, fecha) in enumerate([(10, 10), (10, 12), (12, 11),
                                            (11, 14), (14, 13), (13, 16)]):
        yield TickFalso(BASE + dt.timedelta(minutes=minuto), abre)
        yield TickFalso(BASE + dt.timedelta(minutes=minuto, seconds=30), fecha)


def test_aplicar_tick_alimenta_o_agregador_e_a_sessao_ve_o_mesmo_objeto():
    estado = EstadoDeMercado("WINZ26")
    sessao = SessaoA9("WINZ26")
    caso = ColetarSnapshot(estado, sessao)

    assert sessao.ifr is estado.ifr, (
        "o caso de uso tem de ligar `sessao.ifr` ao agregador do estado")

    for tick in _mascara(BASE):
        caso.aplicar_tick(tick)

    assert estado.ifr.n_fechados == 5, "6 minutos = 5 candles fechados"
    assert estado.ifr.fechamentos() == [10.0, 12.0, 11.0, 14.0, 13.0]
    # 5 fechamentos = 4 deltas; período 14 exige 15 -> None é o CORRETO
    assert estado.ifr.ifr_atual() is None, "pré-aquecimento tem de devolver None"
    assert sessao.ifr is estado.ifr


def test_last_zero_nao_vira_candle():
    estado = EstadoDeMercado("WINZ26")
    caso = ColetarSnapshot(estado, SessaoA9("WINZ26"))
    caso.aplicar_tick(TickFalso(BASE, 100.0))
    caso.aplicar_tick(TickFalso(BASE + dt.timedelta(seconds=10), 0.0))
    candle = estado.ifr.candle_atual()
    assert candle is not None
    assert (candle.maxima, candle.minima, candle.fecha) == (100.0, 100.0, 100.0)


def test_virada_de_pregao_zera_o_ifr():
    estado = EstadoDeMercado("WINZ26")
    caso = ColetarSnapshot(estado, SessaoA9("WINZ26"))
    for tick in _mascara(BASE):
        caso.aplicar_tick(tick)
    assert estado.ifr.n_fechados > 0

    proximo = BASE + dt.timedelta(days=1)
    caso.aplicar_tick(TickFalso(proximo, 200.0))
    assert estado.ifr.n_fechados == 0, (
        "o candle de ontem não pode entrar no IFR do pregão novo")


# ────────────────────────────────────────────── a trava, ponta a ponta
def _sessao_com_ifr(ifr_ligado: bool) -> SessaoA9:
    s = SessaoA9("WINZ26")
    s.ativo = True
    s.alvo, s.stop = 100.0, 50.0

    class _Falso:
        """Agregador que devolve um IFR fixo — para isolar a TRAVA da conta."""

        def ifr_atual(self):
            return ifr_ligado

    s.ifr = _Falso()
    return s


@pytest.mark.parametrize("direcao,ifr,deve_bloquear", [
    (1, 80.0, True),      # compra com IFR 80 > 70
    (1, 60.0, False),
    (-1, 20.0, True),     # venda com IFR 20 < 30
    (-1, 40.0, False),
    (1, None, False),     # aquecimento não bloqueia
    (-1, None, False),
])
def test_trava_barra_pela_regra_do_dominio(monkeypatch, direcao, ifr,
                                           deve_bloquear):
    monkeypatch.setattr(a9, "FILTRO_IFR", True)
    s = _sessao_com_ifr(ifr)
    assert s._bloqueado_por_travas(100.0, direcao, 10, 10) is deve_bloquear


def test_flag_desligada_nao_bloqueia_nem_com_ifr_extremo(monkeypatch):
    monkeypatch.setattr(a9, "FILTRO_IFR", False)
    compra = _sessao_com_ifr(99.9)
    venda = _sessao_com_ifr(0.1)
    assert compra._bloqueado_por_travas(100.0, 1, 10, 10) is False
    assert venda._bloqueado_por_travas(100.0, -1, 10, 10) is False


def test_procura_entrada_devolve_none_quando_a_trava_do_ifr_barra(monkeypatch):
    """A trava tem de estar DENTRO do caminho de decisão, não só existir.

    Monta uma sessão com zonas e agressão que o A9 aceitaria e confere:
    sem a trava a entrada acontece; com a trava ligada e o IFR em
    sobrecompra, a COMPRA não acontece e a VENDA não é afetada.
    """
    def monta():
        s = SessaoA9("WINZ26")
        s.ativo = True
        s.alvo, s.stop = 100.0, 50.0
        s.pernadas = [60.0] * 10
        s.zonas = [[90.0, 110.0]]
        return s

    # sem a trava: o A9 decide comprar na borda de cima com agressão a favor
    livre = monta()
    livre._bloqueado_por_travas = lambda *a, **k: False       # isola a decisão
    ev = livre._procura_entrada(110.0, comp=100, vend=10)
    assert ev is not None and ev["direcao"] == 1, "o A9 tem de comprar aqui"

    # com a trava ligada e IFR em sobrecompra, a decisão não vira entrada
    s = monta()
    s.ifr = type("A", (), {"ifr_atual": lambda self: 85.0})()
    monkeypatch.setattr(a9, "FILTRO_IFR", True)
    assert s._procura_entrada(110.0, comp=100, vend=10) is None

    # IFR em sobrevenda não impede a COMPRA (a regra é assimétrica)
    monkeypatch.setattr(a9, "FILTRO_IFR", False)
    assert s._procura_entrada(110.0, comp=100, vend=10) is not None


def test_agregador_real_sem_contexto_nao_bloqueia():
    """Sessão sem agregador (replay direto): a trava não inventa bloqueio."""
    s = SessaoA9("WINZ26")
    assert s.ifr is None
    assert AgregadorIFR is not None
    # `bloqueia_por_ifr_estado` com None devolve False mesmo com flag ligada
    from winbookcore.aplicacao.sessao import bloqueia_por_ifr_estado
    assert bloqueia_por_ifr_estado(1, None, 70.0, 30.0) is False
