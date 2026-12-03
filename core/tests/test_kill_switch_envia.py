"""O kill switch tem de ENVIAR a ordem de fechamento — com o ExecutorMT5 real.

POR QUE ESTE TESTE (03/12/2026 — achado K1 da auditoria)
    O guardião chamava `self.executor.enviar_dict(req)`, método que NÃO existe
    em `ExecutorMT5` (só `enviar`, `posicoes`, `negocios`). Resultado medido:
    limite de perda estourado -> `zerar=True`, log "EMERGENCIA ATIVA",
    **0 ordens enviadas**, posição segue aberta.

    Os 14 testes de `test_emergencia_zeragem.py` e os 14 de
    `test_guardiao_risco.py` passavam porque o DUBLÊ `Conta` define
    `enviar_dict`. O real não. Nenhum teste montava o adaptador de verdade.

O QUE ESTE TESTE FAZ DIFERENTE
    Monta `GuardiaoDeRisco(ExecutorMT5(fonte_falsa), ...)` — o adaptador REAL,
    com uma fonte que registra chamadas. A fonte imita o que o `ClienteMT5`
    expõe (`ordem_habilitada`, `envia_ordem`, `posicoes`, `negocios`).

    A prova principal: o sistema NÃO PODE declarar seguro enquanto a posição
    simulada continuar aberta.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from winbookcore.adaptadores.mt5 import ExecutorMT5  # noqa: E402
from winbookcore.aplicacao.guardiao_risco import (  # noqa: E402
    MAGIC_WINBOOKLAB,
    GuardiaoDeRisco,
)
from winbookcore.dominio.risco import LimitesRisco  # noqa: E402

SIMB = "WINZ26"


class ClienteFalso:
    """Imita o `ClienteMT5` que `ExecutorMT5` chama via `self._fonte._c`."""

    def __init__(self, habilitado: bool = True):
        self.habilitado = habilitado
        #: Toda ordem que chega ao `order_send` simulado.
        self.ordens: list[dict] = []

    def ordem_habilitada(self) -> bool:
        return self.habilitado

    def envia_ordem(self, etapa, direcao, volume, preco, simbolo=None,
                    magic=None, ident=None):
        """Abertura: (etapa, direcao, volume, preco)."""
        self.ordens.append({
            "tipo": "abertura", "etapa": etapa, "direcao": direcao,
            "volume": volume, "preco": preco, "simbolo": simbolo,
            "magic": magic, "ident": ident,
        })
        return {"retcode": 10009, "comment": "done",
                "price": preco, "volume": volume}

    def envia_ordem_crua(self, request: dict):
        """Fechamento: payload PRONTO com `position` — é o que o MT5 fecha."""
        self.ordens.append({"tipo": "crua", **request})
        return {"retcode": 10009, "comment": "done",
                "price": request.get("price"),
                "volume": request.get("volume")}


class FonteFalsa:
    """Imita a `FonteMT5` injetada no `ExecutorMT5` pelo wiring."""

    def __init__(self, posicoes: list[dict], habilitado: bool = True,
                 fecha_de_verdade: bool = True):
        self._c = ClienteFalso(habilitado)
        self._posicoes = list(posicoes)
        self.fecha_de_verdade = fecha_de_verdade
        self.consultas = 0

    def posicoes(self, symbol=None):
        self.consultas += 1
        # Quando `fecha_de_verdade`, a ordem de fechamento remove a posição —
        # é o que o MT5 faz. Sem isso a consulta continuaria vendo a posição
        # e o zeramento nunca confirmaria (que é o comportamento correto).
        if self.fecha_de_verdade and self._c.ordens:
            self._posicoes = []
        return list(self._posicoes)

    def negocios(self, de, ate, symbol=None):
        return []


def posicao(**kw) -> dict:
    """Posição com os campos que o MT5 REAL devolve em `positions_get`."""
    p = {"ticket": 777, "magic": MAGIC_WINBOOKLAB, "symbol": SIMB,
         "volume": 1.0, "type": 0, "profit": -500.0,
         "price_open": 100000.0, "price_current": 99900.0,
         "comment": "a9-entrada"}
    p.update(kw)
    return p


def monta(posicoes, *, habilitado=True, limite=-300.0,
          fecha_de_verdade=True):
    fonte = FonteFalsa(posicoes, habilitado, fecha_de_verdade)
    executor = ExecutorMT5(fonte)
    guardiao = GuardiaoDeRisco(executor, LimitesRisco(perda_dia_pts=limite),
                               symbol=SIMB, magic=MAGIC_WINBOOKLAB)
    return fonte, guardiao


@pytest.fixture(autouse=True)
def _sem_espera(monkeypatch):
    """A espera entre tentativas é para o BROKER, não para o teste.

    `zerar()` dorme `espera_s=0.5` entre as 3 tentativas, o que custava 1,5 s
    por teste e 4,5 s no arquivo. O comportamento testado é o de enviar e
    confirmar; o relógio do broker não precisa passar de verdade. Zerar o
    sono não afrouxa nenhuma asserção.
    """
    import winbookcore.aplicacao.emergencia as em
    monkeypatch.setattr(em.time, "sleep", lambda s: None, raising=False)


# ─────────────────────────────────────────────── a prova principal

def test_kill_switch_envia_ordem_de_fechamento_com_executor_real():
    """O DEFEITO K1: guardião detectava o limite e não enviava nada."""
    fonte, guardiao = monta([posicao()])

    d = guardiao.avaliar(idade_dado_s=0.2, tem_indeterminada=False,
                         perdas_consecutivas=0)

    assert d["permitido"] is False, "entrada foi autorizada com a perda estourada"
    assert d["zerar"] is True, "o limite de perda não pediu zeramento"
    assert len(fonte._c.ordens) >= 1, (
        "K1: o kill switch pediu zeramento e NÃO enviou ordem alguma. "
        "O guardião chama executor.enviar_dict(), que não existe em "
        "ExecutorMT5 (só enviar/posicoes/negocios).")


def test_nao_declara_seguro_enquanto_a_posicao_continua_aberta():
    """A prova que a auditoria exigiu: sucesso só com a posição fechada."""
    # A corretora ACEITA o envio (retcode 10009) mas a posição nunca sai.
    fonte, guardiao = monta([posicao()], fecha_de_verdade=False)

    guardiao.avaliar(idade_dado_s=0.2, tem_indeterminada=False,
                     perdas_consecutivas=0)

    assert guardiao.zeragem is not None, "zeramento nem foi tentado"
    assert guardiao.zeragem["seguro"] is False, (
        "declarou seguro com a posição AINDA ABERTA — é o pior modo de falha")
    assert guardiao.zeragem["resistiram"], "não registrou a posição resistente"


def test_posicao_vendida_tambem_e_fechada():
    fonte, guardiao = monta([posicao(ticket=888, type=1)])

    guardiao.avaliar(idade_dado_s=0.2, tem_indeterminada=False,
                     perdas_consecutivas=0)

    assert len(fonte._c.ordens) >= 1, "posição vendida não gerou fechamento"


def test_duas_posicoes_geram_duas_ordens():
    fonte, guardiao = monta([posicao(), posicao(ticket=888, type=1)])

    guardiao.avaliar(idade_dado_s=0.2, tem_indeterminada=False,
                     perdas_consecutivas=0)

    assert len(fonte._c.ordens) >= 2, (
        f"2 posições abertas, {len(fonte._c.ordens)} ordem(ns) enviada(s)")


def test_capacidade_desligada_nao_envia_mas_nao_mente():
    """Sem MT5_ALLOW_TRADING o adaptador recusa — e o guardião deve saber."""
    fonte, guardiao = monta([posicao()], habilitado=False)

    guardiao.avaliar(idade_dado_s=0.2, tem_indeterminada=False,
                     perdas_consecutivas=0)

    assert guardiao.zeragem["seguro"] is False
    assert not fonte._c.ordens, "enviou ordem com ALLOW_TRADING desligado"


def test_sem_posicao_nao_envia_nada():
    fonte, guardiao = monta([], limite=-300.0)

    d = guardiao.avaliar(idade_dado_s=0.2, tem_indeterminada=False,
                         perdas_consecutivas=0)

    assert d["zerar"] is False
    assert not fonte._c.ordens


def test_limite_nao_estourado_nao_zera():
    fonte, guardiao = monta([posicao(profit=-100.0)], limite=-300.0)

    d = guardiao.avaliar(idade_dado_s=0.2, tem_indeterminada=False,
                         perdas_consecutivas=0)

    assert d["permitido"] is True
    assert d["zerar"] is False
    assert not fonte._c.ordens


# ───────────────────────────────────────── o contrato de fiação

def test_executor_real_tem_o_metodo_que_o_guardiao_chama():
    """Trava o contrato: se o guardião chamar um método novo, ele existe."""
    ex = ExecutorMT5(FonteFalsa([]))
    assert hasattr(ex, "enviar"), "ExecutorMT5 perdeu `enviar`"
    assert hasattr(ex, "posicoes"), "ExecutorMT5 perdeu `posicoes`"
    assert hasattr(ex, "negocios"), "ExecutorMT5 perdeu `negocios`"
