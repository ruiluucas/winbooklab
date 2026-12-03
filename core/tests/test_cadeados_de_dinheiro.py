"""Os três cadeados que a suíte deixava passar em verde.

POR QUE ESTE ARQUIVO (03/12/2026 — mutation testing, Rodada 2 e 3)
    Três mutações perigosas deixavam a suíte inteira VERDE:

      M2  `ordem_habilitada()` -> `return True`
          (MT5_ALLOW_TRADING deixa de existir no ClienteMT5)
      M5  `ok = retcode == 10009` -> `ok = True`
          (o adaptador aceita QUALQUER resposta como execução)
      M8  remover a exigência de CONFIRMO em `valida_modo`
          (modo real sem confirmação explícita)

    Cada um é um cadeado de dinheiro. Um teste que não morde neles não
    protege nada — só dá sensação de cobertura.

O QUE ESTES TESTES FAZEM DE DIFERENTE
    Exercitam o OBJETO REAL (`ExecutorMT5`, `ClienteMT5.ordem_habilitada`,
    `valida_modo`) e afirmam o comportamento de RECUSA. Não usam dublê de
    executor: a recusa é o próprio objeto sendo testado.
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
from winbookcore.aplicacao.tratar_comando import valida_modo  # noqa: E402
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402

SIMB = "WINZ26"


class ClienteFalso:
    """Cliente mínimo — o que importa é o que o EXECUTOR faz com a resposta."""

    def __init__(self, habilitado=True, resposta=None):
        self.habilitado = habilitado
        self.resposta = resposta
        self.chamadas = 0

    def ordem_habilitada(self):
        return self.habilitado

    def envia_ordem(self, *a, **k):
        self.chamadas += 1
        return self.resposta

    def envia_ordem_crua(self, request):
        self.chamadas += 1
        return self.resposta


class FonteFalsa:
    def __init__(self, habilitado=True, resposta=None):
        self._c = ClienteFalso(habilitado, resposta)

    def posicoes(self, symbol=None):
        return []

    def negocios(self, de, ate, symbol=None):
        return []


# ═══════════════════════════════════════════════════ M2: a CAPACIDADE

def test_m2_ordem_habilitada_le_a_variavel_de_ambiente(monkeypatch):
    """O ClienteMT5 REAL tem de ler MT5_ALLOW_TRADING, não devolver True.

    Mutação M2 troca o corpo por `return True` — este teste falha.
    """
    from winbookcore.mt5_cliente import ClienteMT5

    monkeypatch.delenv("MT5_ALLOW_TRADING", raising=False)
    c = ClienteMT5.__new__(ClienteMT5)          # sem conectar na ponte
    assert c.ordem_habilitada() is False, (
        "sem MT5_ALLOW_TRADING a capacidade tem de estar DESLIGADA; "
        "`return True` aqui é o cadeado removido")

    monkeypatch.setenv("MT5_ALLOW_TRADING", "0")
    assert c.ordem_habilitada() is False, "'0' não é '1'"

    monkeypatch.setenv("MT5_ALLOW_TRADING", "1")
    assert c.ordem_habilitada() is True, "'1' tem de ligar a capacidade"

    monkeypatch.setenv("MT5_ALLOW_TRADING", "true")
    assert c.ordem_habilitada() is False, "só o literal '1' liga"


def test_m2_executor_recusa_quando_a_capacidade_esta_desligada():
    """O executor REAL devolve ok=False e NÃO chama o cliente."""
    fonte = FonteFalsa(habilitado=False)
    ex = ExecutorMT5(fonte)

    r = ex.enviar("entrada", 1, 1.0, 100000.0, SIMB, ident="x")

    assert r.ok is False, "enviou ordem com MT5_ALLOW_TRADING desligado"
    assert "MT5_ALLOW_TRADING" in (r.detalhe or ""), r.detalhe
    assert fonte._c.chamadas == 0, (
        "chegou a chamar envia_ordem com a capacidade desligada")


def test_m2_fechamento_de_emergencia_tambem_respeita_a_capacidade():
    """O zeramento NÃO é exceção ao cadeado."""
    fonte = FonteFalsa(habilitado=False)
    ex = ExecutorMT5(fonte)

    r = ex.enviar_dict({"action": 1, "position": 1, "volume": 1.0,
                        "type": 1, "price": 100000.0, "symbol": SIMB})

    assert r.get("retcode") is None, "fechou posição com a capacidade desligada"
    assert fonte._c.chamadas == 0


# ═══════════════════════════════════ M5: só 10009 é execução

@pytest.mark.parametrize("resposta", [
    None,                       # ponte devolveu None
    {},                         # dict vazio
    {"retcode": None},          # retcode ausente
    {"retcode": 10013},         # INVALID_REQUEST
    {"retcode": 10018},         # MARKET_CLOSED
    {"retcode": 10004},         # REQUOTE
    {"retcode": 0},             # lixo
    "ok",                       # objeto inesperado
])
def test_m5_resposta_que_nao_e_10009_nunca_e_execucao(resposta):
    """`ok = True` para qualquer resposta é o que a mutação M5 faz."""
    fonte = FonteFalsa(habilitado=True, resposta=resposta)
    ex = ExecutorMT5(fonte)

    r = ex.enviar("entrada", 1, 1.0, 100000.0, SIMB, ident="x")

    assert r.ok is False, (
        f"resposta {resposta!r} foi tratada como ORDEM EXECUTADA. "
        f"Só retcode 10009 (TRADE_RETCODE_DONE) é execução.")


def test_m5_10009_e_a_unica_resposta_que_confirma():
    """O contrapositivo: com 10009, e só com ele, ok=True."""
    fonte = FonteFalsa(habilitado=True,
                       resposta={"retcode": 10009, "price": 100000.0,
                                 "volume": 1.0})
    ex = ExecutorMT5(fonte)

    r = ex.enviar("entrada", 1, 1.0, 100000.0, SIMB, ident="x")

    assert r.ok is True
    assert r.preco_exec == 100000.0


def test_m5_10009_sem_preco_nao_e_preenchimento_confirmado():
    """Executou mas o broker não disse o preço: não inventar."""
    fonte = FonteFalsa(habilitado=True, resposta={"retcode": 10009})
    ex = ExecutorMT5(fonte)

    r = ex.enviar("entrada", 1, 1.0, 100000.0, SIMB, ident="x")

    assert r.preco_exec is None, (
        "assumiu o preço planejado — isso é inventar fill")


# ═══════════════════════════════════════ M8: o cadeado do CONFIRMO

@pytest.mark.parametrize("confirmacao", [
    None, "", "confirmo", "CONFIRMO ", " CONFIRMO", "Confirmo", "sim", 1, True,
])
def test_m8_modo_real_sem_o_literal_confirmo_e_recusado(confirmacao):
    """Só o literal exato 'CONFIRMO' autoriza. Remover isto é a mutação M8."""
    ok, modo, motivo = valida_modo({"modo": "real",
                                   "confirmacao": confirmacao})
    assert ok is False, (
        f"confirmacao={confirmacao!r} abriu modo REAL. "
        f"Modo real sem 'CONFIRMO' explícito é ordem acidental.")
    assert modo is None
    assert "CONFIRMO" in (motivo or "")


def test_m8_confirmo_exato_autoriza():
    ok, modo, motivo = valida_modo({"modo": "real",
                                    "confirmacao": "CONFIRMO"})
    assert ok is True
    assert modo == "real"


def test_m8_sessao_direta_tambem_exige_o_confirmo():
    """Chamador que fura o TratarComando não fura a regra."""
    s = SessaoA9(SIMB, modo="paper")

    r = s.ligar("real", None)

    assert r["ok"] is False, "ligou em REAL sem confirmação"
    assert s.modo == "paper", f"estado virou {s.modo!r} sem autorização"


def test_m8_sessao_com_confirmo_entra_em_real():
    s = SessaoA9(SIMB, modo="paper")

    r = s.ligar("real", "CONFIRMO")

    assert r["ok"] is True
    assert s.modo == "real"
