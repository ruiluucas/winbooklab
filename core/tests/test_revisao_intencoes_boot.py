"""Revisão de intenções pendentes no boot — sem reenviar, sem presumir.

POR QUE ESTES TESTES (02/12/2026 — P0.1)
    Gravar a intenção em disco só vale se ALGUÉM a ler no reinício. E a
    leitura tem três desfechos distintos, que não podem ser confundidos:

      corretora tem posição    -> houve execução; avisa, NÃO mexe no estado
      corretora não tem        -> não virou posição; fecha como indeterminada
      corretora não responde   -> não sei; avisa e não mexe em NADA
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.infra.diario_intencoes import DiarioDeIntencoes  # noqa: E402
from winbookcore.infra.revisao_intencoes import (  # noqa: E402
    _revisa_intencoes_pendentes,
)


def _intencao(estado="criada"):
    from winbookcore.dominio.intencao import Intencao

    return Intencao(
        id="a9-entrada-1796236117478-a3f1", etapa="entrada", symbol="WINZ26",
        direcao=1, volume=1.0, preco_planejado=178000.0,
        criada_em=1796236117.478, estado=estado,
    )


class Sessao:
    def __init__(self):
        self.ultimo_erro = None
        self.estado_indeterminado = None


class Executor:
    def __init__(self, resposta):
        self._r = resposta
        self.enviou = False

    def posicoes(self, symbol=None):
        return self._r


class Decidir:
    def __init__(self, diario, executor):
        self.diario = diario
        self.executor = executor


class App:
    def __init__(self, decidir, sessao):
        self.decidir = decidir
        self.sessao = sessao


def _cenario(tmp_path, resposta_posicoes, estado="criada"):
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)
    d.registrar(_intencao(estado))
    s = Sessao()
    return App(Decidir(d, Executor(resposta_posicoes)), s), s, DiarioDeIntencoes(arq)


# --------------------------------------------------------------- casos
def test_corretora_com_posicao_avisa_e_nao_altera_estado(tmp_path):
    """Executou com resposta perdida: o operador tem de saber. Não se mexe."""
    app, s, _ = _cenario(tmp_path, [{"ticket": 42, "price_open": 178050.0}])
    pend = _revisa_intencoes_pendentes(app)

    assert len(pend) == 1
    assert s.estado_indeterminado is not None, (
        "havia posicao na corretora e o boot nao avisou — o sistema "
        "operaria achando que esta zerado")
    assert "posicao(oes) aberta(s)" in s.estado_indeterminado["motivo"]
    # Nenhuma ordem foi enviada: reenviar duplicaria a exposicao.
    assert app.decidir.executor.enviou is False


def test_corretora_sem_posicao_marca_indeterminada(tmp_path):
    """Não virou posição — mas pode ter aberto e fechado. Não se presume."""
    app, s, d = _cenario(tmp_path, [])
    _revisa_intencoes_pendentes(app)

    pend = DiarioDeIntencoes(d.caminho).pendentes()
    assert len(pend) == 1
    assert pend[0].estado == "indeterminada", (
        "marcou como 'falhou' sem consultar o historico — pode ter "
        "executado e fechado")
    # Não há posição aberta suspeita: não se marca `estado_indeterminado`
    # (que é para divergência ATIVA). O aviso fica em `ultimo_erro`.
    assert "sem posicao aberta" in (s.ultimo_erro or "")


def test_consulta_indisponivel_nao_presume_nada(tmp_path):
    """Sem resposta da corretora não há como saber. Diz isso e para."""
    app, s, d = _cenario(tmp_path, None)     # None = "não sei"
    _revisa_intencoes_pendentes(app)

    assert "indisponivel" in (s.estado_indeterminado or {}).get("motivo", "")
    assert "Conferir a mao" in (s.ultimo_erro or "")
    # A intenção continua pendente para uma próxima revisão.
    assert len(DiarioDeIntencoes(d.caminho).pendentes()) == 1


def test_sem_pendentes_nao_faz_nada(tmp_path):
    """Boot limpo não inventa pendência nem consulta a corretora à toa."""
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)

    class ExecutorNaoChamado:
        def posicoes(self, symbol=None):
            raise AssertionError("consultou a corretora sem intencao pendente")

    s = Sessao()
    app = App(Decidir(d, ExecutorNaoChamado()), s)
    assert _revisa_intencoes_pendentes(app) == []
    assert s.ultimo_erro is None


def test_diario_ilegivel_nao_derruba_o_boot(tmp_path):
    """Revisão que falha não pode impedir o sistema de subir."""
    class DiarioQuebrado:
        def pendentes(self):
            raise OSError("disco solto")

    s = Sessao()
    app = App(Decidir(DiarioQuebrado(), Executor([])), s)
    assert _revisa_intencoes_pendentes(app) == []   # não levanta
