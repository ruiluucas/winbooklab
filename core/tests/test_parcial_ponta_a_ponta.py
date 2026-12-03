"""Ponta a ponta: execução parcial com resposta perdida e reinício.

O CENÁRIO OBRIGATÓRIO (02/12/2026 — P0.2)
    Ordem de 5. A corretora executa 2. A resposta se perde. O processo
    reinicia. A recuperação tem de encontrar os 2 REAIS — não reconstruir os
    5 planejados, nem reenviar os 3 restantes às cegas.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from tests.test_aplicacao import forca_entrada, sessao_do_dia  # noqa: E402
from winbookcore.aplicacao.decidir_entrada import DecidirEntrada  # noqa: E402
from winbookcore.dominio.correlacao import (  # noqa: E402
    ENC_UNICA,
    correlaciona,
)
from winbookcore.dominio.mercado import ResultadoOrdem  # noqa: E402

SIMB = "WINZ26"
MAGIC = 20261118


class ExecutorParcial:
    """Executa parcial e devolve o volume REAL — como o MT5 faz."""

    def __init__(self, executado=2.0, pedido=5.0):
        self.executado = executado
        self.pedido = pedido
        self.chamadas: list = []

    def enviar(self, etapa, direcao, volume, preco, symbol, ident=None):
        self.chamadas.append({"etapa": etapa, "volume": volume,
                              "ident": ident})
        return ResultadoOrdem(etapa, True, None, preco_exec=preco,
                              volume_exec=self.executado)


def _com_volume(caso, volume):
    """Ajusta o volume pedido sem tocar na constante global do módulo."""
    import winbookcore.aplicacao.decidir_entrada as de
    de.VOLUME_POR_TRADE = volume


# ------------------------------------------------- posição assume o real
def test_posicao_assume_o_volume_EXECUTADO():
    """2 de 5: a posição carrega 2, não 5."""
    s = sessao_do_dia("real")
    ex = ExecutorParcial(executado=2.0)
    caso = DecidirEntrada(s, executor=ex)
    _com_volume(caso, 5.0)
    try:
        forca_entrada(s, "compra")
        caso.executar()
    finally:
        _com_volume(caso, 1.0)

    assert s.posicao is not None
    assert s.posicao.get("volume") == 2.0, (
        f"posicao assumiu {s.posicao.get('volume')} contratos com 2 "
        f"executados — stop e alvo protegeriam volume inexistente")
    assert s.posicao.get("volume_planejado") == 5.0, (
        "perdeu o volume pedido: a divergencia sumiu em vez de ficar visivel")


def test_parcial_reancora_alvo_e_stop_no_preco_real():
    s = sessao_do_dia("real")
    ex = ExecutorParcial(executado=2.0)
    caso = DecidirEntrada(s, executor=ex)
    _com_volume(caso, 5.0)
    try:
        forca_entrada(s, "compra")
        caso.executar()
    finally:
        _com_volume(caso, 1.0)

    p = s.posicao
    assert p["entrada"] == p["alvoPreco"] - p["alvo"]
    assert p["entrada"] == p["stopPreco"] + p["stop"]


def test_parcial_avisa_no_ultimo_erro():
    """Execução parcial não é 'tudo certo': o operador precisa saber."""
    s = sessao_do_dia("real")
    ex = ExecutorParcial(executado=2.0)
    caso = DecidirEntrada(s, executor=ex)
    _com_volume(caso, 5.0)
    try:
        forca_entrada(s, "compra")
        caso.executar()
    finally:
        _com_volume(caso, 1.0)

    assert "parcial" in (s.ultimo_erro or "").lower()


def test_parcial_nao_reenvia_o_restante():
    """Reenviar os 3 restantes duplicaria se o broker ainda puder preencher."""
    s = sessao_do_dia("real")
    ex = ExecutorParcial(executado=2.0)
    caso = DecidirEntrada(s, executor=ex)
    _com_volume(caso, 5.0)
    try:
        forca_entrada(s, "compra")
        caso.executar()
    finally:
        _com_volume(caso, 1.0)

    assert len(ex.chamadas) == 1, (
        f"enviou {len(ex.chamadas)} ordens para uma execucao parcial — "
        f"reenviar o restante pode DUPLICAR a exposicao")


# --------------------------------------- recuperação depois do reinício
def test_reinicio_encontra_os_2_reais_nao_os_5_planejados():
    """A recuperação correlaciona com o volume REAL da corretora."""
    from winbookcore.dominio.intencao import Intencao, novo_id_sequencial

    it = Intencao(
        id=novo_id_sequencial("entrada", 1796236117478, 1),
        etapa="entrada", symbol=SIMB, direcao=1, volume=5.0,
        preco_planejado=178000.0, criada_em=1796236117.478, estado="criada",
    )

    # A corretora tem 2, com comment ALTERADO (nada do id sobrevive).
    posicao = {"ticket": 77, "symbol": SIMB, "magic": MAGIC, "type": 0,
               "volume": 2.0, "time": 1796236118, "price_open": 178005.0,
               "comment": "Partial fill"}

    achado = correlaciona(it, posicoes=[posicao])
    assert achado.tipo == ENC_UNICA, (
        f"a execucao parcial nao foi reconhecida ({achado.motivo}) — o "
        f"sistema concluiria 'nao executou' com 2 contratos abertos")
    assert achado.posicao["volume"] == 2.0, (
        "reconstruiu os 5 planejados em vez dos 2 reais")


def test_volume_maior_que_o_pedido_nao_casa_na_recuperacao():
    """Contraprova: 8 contratos não são os 5 que pedimos."""
    from winbookcore.dominio.intencao import Intencao

    it = Intencao(id="a9-entrada-1796236117478-001", etapa="entrada",
                  symbol=SIMB, direcao=1, volume=5.0,
                  preco_planejado=178000.0, criada_em=1796236117.478)

    outra = {"ticket": 78, "symbol": SIMB, "magic": MAGIC, "type": 0,
             "volume": 8.0, "time": 1796236118, "comment": "Order filled"}

    from winbookcore.dominio.correlacao import ENC_NENHUMA

    assert correlaciona(it, posicoes=[outra]).tipo == ENC_NENHUMA


# --------------------------------------------- nada executado
def test_zero_executado_desfaz_sem_adotar():
    """A corretora respondeu e não executou: falha confirmada, sem posição."""
    s = sessao_do_dia("real")
    ex = ExecutorParcial(executado=0.0)
    caso = DecidirEntrada(s, executor=ex)
    forca_entrada(s, "compra")
    caso.executar()

    assert s.posicao is None, "adotou posicao com volume zero executado"
    assert "NAO executou volume" in (s.ultimo_erro or "")
