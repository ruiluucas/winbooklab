"""O portão de risco bloqueia entrada — e nunca bloqueia saída.

POR QUE (02/12/2026)
    Os helpers e o guardião existiam; faltava a ligação que faz o bloqueio
    valer. Um portão que ninguém testa é a mesma coisa que um portão aberto.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from tests.test_aplicacao import forca_entrada, sessao_do_dia  # noqa: E402
from winbookcore.aplicacao.decidir_entrada import DecidirEntrada  # noqa: E402


class Risco:
    """Guardião mínimo: só carrega `decisao`, que é o contrato."""

    def __init__(self, decisao=None):
        self.decisao = decisao


class Executor:
    def __init__(self):
        self.chamadas: list = []

    def enviar(self, etapa, direcao, volume, preco, symbol, ident=None):
        from winbookcore.dominio.mercado import ResultadoOrdem

        self.chamadas.append(etapa)
        return ResultadoOrdem(etapa, True, None, preco_exec=preco,
                              volume_exec=volume)


def _caso(risco, **kw):
    s = sessao_do_dia("real")
    ex = Executor()
    return DecidirEntrada(s, executor=ex, risco=risco, **kw), s, ex


# ------------------------------------------------------------- bloqueio
def test_limite_estourado_bloqueia_a_entrada():
    r = Risco({"permitido": False, "motivo": "perda do dia -320 pts"})
    caso, s, ex = _caso(r)
    forca_entrada(s, "compra")
    caso.executar()

    assert ex.chamadas == [], "enviou ordem com o risco bloqueando"
    assert "BLOQUEADA" in (s.ultimo_erro or "")
    assert "perda do dia" in (s.ultimo_erro or "")


def test_bloqueio_nao_persiste_intencao():
    """Ordem que não sai não pode virar pendente no diário.

    Se persistisse, o boot "conferiria" uma ordem que nunca existiu.
    """
    import tempfile
    from winbookcore.infra.diario_intencoes import DiarioDeIntencoes

    with tempfile.TemporaryDirectory() as d:
        arq = Path(d) / "i.json"
        r = Risco({"permitido": False, "motivo": "x"})
        caso, s, ex = _caso(r, diario=DiarioDeIntencoes(arq))
        forca_entrada(s, "compra")
        caso.executar()

        assert DiarioDeIntencoes(arq).todas() == [], (
            "gravou intencao de ordem bloqueada — falso pendente no boot")


def test_risco_ainda_nao_avaliado_bloqueia():
    """`decisao is None` não é 'liberado': é 'não sei'."""
    caso, s, ex = _caso(Risco(None))
    forca_entrada(s, "compra")
    caso.executar()

    assert ex.chamadas == []
    assert "nao avaliado" in (s.ultimo_erro or "")


# -------------------------------------------------------------- liberado
def test_risco_permitindo_nao_interfere():
    r = Risco({"permitido": True, "motivo": ""})
    caso, s, ex = _caso(r)
    forca_entrada(s, "compra")
    caso.executar()

    assert ex.chamadas == ["entrada"], "bloqueou entrada permitida"


def test_sem_guardiao_entrada_livre():
    """`risco=None` = nenhuma camada ligada (teste, paper). Não inventa bloqueio."""
    caso, s, ex = _caso(None)
    forca_entrada(s, "compra")
    caso.executar()

    assert ex.chamadas == ["entrada"]


# ---------------------------------------------------------------- saída
def test_saida_NUNCA_e_bloqueada():
    """Fechar reduz exposição. Bloquear saída manteria aberto o que se quer fechar.

    Este é o erro simétrico ao de bloquear entrada às cegas: um portão
    simétrico demais prende a posição justamente quando ela precisa sair.
    """
    r = Risco({"permitido": False, "motivo": "perda do dia"})
    s = sessao_do_dia("real")
    ex = Executor()
    caso = DecidirEntrada(s, executor=ex, risco=r)

    # Abre uma posição direto no estado (simulando o que a regra faria).
    s.posicao = {"entrada": 178000.0, "direcao": 1, "alvo": 178100.0,
                 "stop": 177950.0, "alvoPreco": 178100.0,
                 "stopPreco": 177950.0, "abre": 0.0}

    evento = {"evento": "saida", "direcao": 1, "entrada": 178000.0,
              "saida": 178050.0}
    caso._aplica_ordem(evento)

    assert ex.chamadas == ["saida"], (
        "bloqueou a SAIDA com o risco estourado — a posicao ficaria aberta "
        "por causa da protecao que devia fecha-la")
