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


def test_sem_pendentes_mas_com_posicao_aberta_marca_indeterminado(tmp_path):
    """SUBSTITUI `test_sem_pendentes_nao_faz_nada` (09/12/2026).

    POR QUE O TESTE ANTIGO ESTAVA ERRADO
        Ele exigia que o boot NÃO consultasse a corretora sem intenção
        pendente, tratando a consulta como desperdício. Medido: é o caminho
        do P0 — o processo cai DEPOIS do retcode 10009 e ANTES de
        `diario.atualizar`; o diário fica limpo, a corretora fica comprada,
        e o core sobe acreditando estar zerado. A próxima entrada DOBRA a
        exposição.

    POR QUE A ALTERNATIVA É SUPERIOR (medida, não estética)
        - Custo: UMA chamada `posicoes()` no boot. É a mesma consulta que o
          guardião de risco já faz por ciclo (`mt5.py:622`, desenhada
          justamente para "a corretora executa e a resposta se perde").
        - Benefício: troca "não sei" por "sei" no único momento em que o
          estado virtual pode divergir sem ninguém olhando.
        - O invariante correto não é "não consultar"; é "não ENVIAR ordem".
          Esse continua travado: a função nunca chama `enviar`.

    O QUE CONTINUA VALENDO DO TESTE ANTIGO
        Boot limpo e conta zerada devolve lista vazia e não inventa erro —
        a segunda metade do teste anterior, preservada abaixo.
    """
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)

    s = Sessao()
    app = App(Decidir(d, Executor([])), s)
    assert _revisa_intencoes_pendentes(app) == []
    assert s.ultimo_erro is None
    assert s.estado_indeterminado is None


def test_sem_pendentes_com_posicao_orfa_nao_deixa_passar(tmp_path):
    """O P0 em si: diário limpo + posição na corretora = estado indeterminado."""
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)

    class ExecutorComPosicao:
        def posicoes(self, symbol=None):
            return [{"ticket": 1, "symbol": "WINZ26", "type": 0, "volume": 1.0}]

    s = Sessao()
    app = App(Decidir(d, ExecutorComPosicao()), s)
    _revisa_intencoes_pendentes(app)

    assert s.estado_indeterminado is not None, (
        "diário limpo virou 'conta zerada' sem perguntar à corretora")
    assert "posicao" in (s.ultimo_erro or "").lower()
    assert "dobraria" in (s.ultimo_erro or "").lower()


def test_diario_ilegivel_nao_derruba_o_boot(tmp_path):
    """Revisão que falha não pode impedir o sistema de subir."""
    class DiarioQuebrado:
        def pendentes(self):
            raise OSError("disco solto")

    s = Sessao()
    app = App(Decidir(DiarioQuebrado(), Executor([])), s)
    assert _revisa_intencoes_pendentes(app) == []   # não levanta
