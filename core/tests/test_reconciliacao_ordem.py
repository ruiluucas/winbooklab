"""Ordem que falha tem que desfazer o estado virtual da sessão.

O BUG (auditoria 02/12/2026, achado #3)
    `sessao.py` criava `self.posicao` no instante do sinal. `DecidirEntrada`
    então mandava a ordem e, se ela falhava, escrevia `ultimo_erro` e seguia.
    A posição virtual continuava aberta.

    Na saída o problema espelhava: a sessão registrava o trade e zerava a
    posição ANTES de saber se o fechamento aconteceu. Se falhava, o motor dava
    a posição por encerrada enquanto ela seguia aberta na corretora —
    exposição real invisível para o sistema.

    O pior caso não é o erro aparecer: é o motor achar que está zerado.

O QUE ESTES TESTES CRAVAM
    1. entrada recusada  -> posição volta a None
    2. saída recusada    -> posição CONTINUA aberta
    3. execução sem preenchimento confirmado -> tratada como NÃO executada
    4. preenchimento em preço diferente     -> alvo/stop reancorados no real
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.decidir_entrada import DecidirEntrada  # noqa: E402
from winbookcore.dominio.mercado import ResultadoOrdem  # noqa: E402


class Executor:
    """Devolve o resultado que o teste mandar."""

    def __init__(self, resultado):
        self._resultado = resultado
        self.chamadas = []

    def enviar(self, etapa, direcao, volume, preco, symbol):
        self.chamadas.append((etapa, direcao, preco))
        if callable(self._resultado):
            return self._resultado(etapa, direcao, preco)
        return self._resultado


class Sessao:
    simbolo = "WINZ26"

    def __init__(self, posicao=None):
        self.posicao = posicao
        self.ultimo_erro = None
        self.ultimo_trade = None


def _posicao(direcao=+1, entrada=100000.0, alvo=60.0, stop=30.0):
    return {
        "abre": 1.0, "entrada": entrada, "direcao": direcao, "borda": 3,
        "alvo": alvo, "stop": stop,
        "alvoPreco": entrada + direcao * alvo,
        "stopPreco": entrada - direcao * stop,
    }


EVENTO_ENTRADA = {"evento": "entrada", "direcao": +1, "entrada": 100000.0,
                  "ts": 1.0, "borda": 3, "alvo": 60.0, "stop": 30.0}
EVENTO_SAIDA = {"evento": "saida", "direcao": +1, "saida": 100060.0,
                "ts": 2.0, "entrada": 100000.0, "borda": 3,
                "alvo": 60.0, "stop": 30.0}


def test_entrada_recusada_nao_deixa_posicao_fantasma():
    """Ordem de entrada rejeitada -> a sessão não pode achar que está posicionada."""
    sessao = Sessao(posicao=_posicao())
    d = DecidirEntrada(sessao=sessao,
                       executor=Executor(ResultadoOrdem("entrada", False, "recusada")))

    d._aplica_ordem(EVENTO_ENTRADA)

    assert sessao.posicao is None, (
        "a ordem de entrada foi RECUSADA e a sessão continua com posição "
        "aberta. O motor administraria uma posição que não existe na "
        "corretora — achado #3.")
    assert sessao.ultimo_erro and "entrada" in sessao.ultimo_erro


def test_saida_recusada_mantem_a_posicao_aberta():
    """Ordem de saída rejeitada -> a posição CONTINUA aberta e é restaurada."""
    sessao = Sessao(posicao=None)     # a sessão já zerou, como faz no _fecha
    d = DecidirEntrada(sessao=sessao,
                       executor=Executor(ResultadoOrdem("saida", False, "recusada")))

    d._aplica_ordem(EVENTO_SAIDA)

    assert sessao.posicao is not None, (
        "a saída falhou e a sessão ficou SEM posição. Na corretora a posição "
        "continua aberta: o motor perdeu a noção de exposição real.")
    assert sessao.posicao["entrada"] == 100000.0
    assert sessao.posicao["direcao"] == +1
    assert sessao.ultimo_erro and "saida" in sessao.ultimo_erro


def test_execucao_sem_preenchimento_e_tratada_como_falha():
    """ok=True mas sem preço = não sei a que preço entrei. Reverte, não assume."""
    sessao = Sessao(posicao=_posicao())
    d = DecidirEntrada(
        sessao=sessao,
        executor=Executor(ResultadoOrdem("entrada", True, None,
                                         preco_exec=None)))

    d._aplica_ordem(EVENTO_ENTRADA)

    assert sessao.posicao is None, (
        "execução sem preenchimento confirmado foi tratada como sucesso. "
        "Assumir o preço planejado seria inventar o fill.")


def test_preenchimento_real_reancora_alvo_e_stop():
    """Executou a 100.020 quando o sinal era 100.000: alvo/stop saem do REAL."""
    pos = _posicao(entrada=100000.0)
    sessao = Sessao(posicao=pos)
    d = DecidirEntrada(
        sessao=sessao,
        executor=Executor(ResultadoOrdem("entrada", True, None,
                                         preco_exec=100020.0, volume_exec=1.0)))

    d._aplica_ordem(EVENTO_ENTRADA)

    assert sessao.posicao["entrada"] == 100020.0
    assert sessao.posicao["alvoPreco"] == pytest.approx(100080.0), (
        "o alvo continuou ancorado no preço planejado; o P&L sairia "
        "deslocado pelo preenchimento real")
    assert sessao.posicao["stopPreco"] == pytest.approx(99990.0)


def test_excecao_do_executor_tambem_reverte():
    """Executor que levanta não pode deixar a posição fantasma."""
    def explode(etapa, direcao, preco):
        raise RuntimeError("socket morreu")

    sessao = Sessao(posicao=_posicao())
    d = DecidirEntrada(sessao=sessao, executor=Executor(explode))
    d._aplica_ordem(EVENTO_ENTRADA)

    assert sessao.posicao is None
    assert "socket morreu" in (sessao.ultimo_erro or "")


def test_adaptador_trata_price_zero_da_ponte_como_nao_confirmado():
    """A ponte devolve `price: 0.0` quando o campo falta — não `None`.

    `0.0` é falsy, então `if preco:` trataria como ausente (certo por acidente)
    mas `if preco is not None` trataria como preenchido em zero (errado). O
    teste crava a leitura correta: 0.0 -> None -> não confirmada.
    """
    from winbookcore.adaptadores.mt5 import _numero_positivo

    assert _numero_positivo(0.0) is None
    assert _numero_positivo(None) is None
    assert _numero_positivo("") is None
    assert _numero_positivo("abc") is None
    assert _numero_positivo(178405.5) == 178405.5
    assert _numero_positivo("178405.5") == 178405.5
