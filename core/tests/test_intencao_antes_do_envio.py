"""A intenção é persistida ANTES do envio — e sobrevive ao crash entre os dois.

POR QUE ESTE TESTE EXISTE (02/12/2026 — P0.1)
    Registrar depois do envio não resolve nada: a janela perigosa é entre
    "decidi enviar" e "sei o que houve". Se o processo morre aí, o disco
    precisa já saber que a ordem foi tentada.

    A prova é uma SONDAGEM DENTRO do envio: o executor consulta o arquivo no
    instante em que é chamado. Se a intenção não estiver lá nesse momento, o
    teste falha — e isso é a única forma de provar a ORDEM dos dois fatos.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from tests.dubles import ExecutorFalso  # noqa: E402
from winbookcore.aplicacao.decidir_entrada import DecidirEntrada  # noqa: E402
from winbookcore.dominio.intencao import LIMITE_COMMENT  # noqa: E402
from winbookcore.infra.diario_intencoes import DiarioDeIntencoes  # noqa: E402


class ExecutorSonda(ExecutorFalso):
    """Lê o diário NO MOMENTO do envio, para provar a ordem dos fatos."""

    def __init__(self, diario, **kw):
        super().__init__(**kw)
        self.diario = diario
        self.visto_no_envio: list[str] = []
        self.ident_recebido: str | None = None

    def enviar(self, etapa, direcao, volume, preco, symbol, ident=None):
        # INSTANTE DECISIVO: se o arquivo ainda estiver vazio aqui, a
        # intenção foi registrada tarde demais.
        self.visto_no_envio = [i.id for i in self.diario().pendentes()]
        self.ident_recebido = ident
        return super().enviar(etapa, direcao, volume, preco, symbol)


@pytest.fixture()
def cenario(tmp_path):
    from tests.test_aplicacao import forca_entrada, sessao_do_dia

    arq = tmp_path / "intencoes.json"
    sessao = sessao_do_dia("real")
    diario = DiarioDeIntencoes(arq)
    exec_ = ExecutorSonda(diario=lambda: diario)
    caso = DecidirEntrada(sessao, executor=exec_, diario=diario)
    forca_entrada(sessao, "compra")
    return caso, exec_, arq, sessao


def test_intencao_ja_esta_em_disco_quando_o_envio_comeca(cenario):
    caso, exec_, arq, _ = cenario
    caso.executar()

    assert exec_.visto_no_envio, (
        "o diario estava VAZIO no instante do envio — a intencao foi gravada "
        "depois, e um crash entre os dois deixaria ordem orfa")
    assert arq.exists(), "nada persistido em disco"


def test_o_id_da_intencao_chega_ao_executor(cenario):
    """O identificador tem de chegar ao envio: é o `comment` da ordem."""
    caso, exec_, _, _ = cenario
    caso.executar()

    assert exec_.ident_recebido is not None, (
        "o executor nao recebeu identificador — a ordem nao pode ser "
        "reencontrada no historico da corretora")
    assert exec_.ident_recebido in exec_.visto_no_envio, (
        "o id enviado nao e o id persistido — a busca posterior falharia")
    assert len(exec_.ident_recebido) <= LIMITE_COMMENT


def test_desfecho_e_gravado_e_nao_fica_pendente(cenario):
    caso, exec_, arq, _ = cenario
    caso.executar()

    d = DiarioDeIntencoes(arq)
    assert d.pendentes() == [], (
        "ordem confirmada continuou pendente — o boot revisitaria à toa")
    todas = d.todas()
    assert len(todas) == 1
    assert todas[0].estado == "confirmada"
    assert todas[0].preco_exec is not None, "preenchimento nao registrado"


def test_crash_entre_envio_e_resposta_deixa_pendente(tmp_path):
    """O cenário real do P0.1, agora coberto.

    Simula o processo morrendo DURANTE o envio: a exceção sobe e nenhum
    desfecho é gravado. Um processo NOVO (novo diário, mesmo arquivo) tem de
    encontrar a intenção pendente.
    """
    from tests.test_aplicacao import forca_entrada, sessao_do_dia

    arq = tmp_path / "intencoes.json"
    sessao = sessao_do_dia("real")
    # `posicoes=None` no dublê -> levanta AttributeError -> "não sei consultar"
    exec_ = ExecutorFalso(falhar=True)
    caso = DecidirEntrada(sessao, executor=exec_, diario=DiarioDeIntencoes(arq))
    forca_entrada(sessao, "compra")
    caso.executar()

    # PROCESSO NOVO
    pend = DiarioDeIntencoes(arq).pendentes()
    assert len(pend) == 1, (
        "apos o envio falhar, o reinicio nao encontra a intencao — "
        "o sistema voltaria a procurar sinal sem saber que ha ordem em voo")
    assert pend[0].estado == "indeterminada"
    assert pend[0].etapa == "entrada"


def test_diario_indisponivel_nao_envia(tmp_path):
    """Sem disco não há registro — e sem registro não se envia.

    Perder o sinal custa a oportunidade; enviar sem rastro custa capital
    quando o crash chega.
    """
    from tests.test_aplicacao import forca_entrada, sessao_do_dia

    class DiarioQuebrado:
        def registrar(self, it):
            raise OSError("No space left on device")

        def atualizar(self, it):
            pass

        def pendentes(self):
            return []

    sessao = sessao_do_dia("real")
    exec_ = ExecutorFalso()
    caso = DecidirEntrada(sessao, executor=exec_, diario=DiarioQuebrado())
    forca_entrada(sessao, "compra")
    caso.executar()

    assert exec_.chamadas == [], (
        "enviou a ordem sem conseguir registrar a intencao — ordem orfa")
    assert "NAO ENVIADA" in (sessao.ultimo_erro or "")
