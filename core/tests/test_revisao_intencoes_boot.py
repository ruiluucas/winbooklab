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

def test_corretora_com_posicao_avisa_e_nao_altera_estado(tmp_path):
    app, s, _ = _cenario(tmp_path, [{"ticket": 42, "price_open": 178050.0}])
    pend = _revisa_intencoes_pendentes(app)

    assert len(pend) == 1
    assert s.estado_indeterminado is not None, (
        "havia posicao na corretora e o boot nao avisou — o sistema "
        "operaria achando que esta zerado")
    assert "posicao(oes) aberta(s)" in s.estado_indeterminado["motivo"]
    assert app.decidir.executor.enviou is False

def test_corretora_sem_posicao_marca_indeterminada(tmp_path):
    app, s, d = _cenario(tmp_path, [])
    _revisa_intencoes_pendentes(app)

    pend = DiarioDeIntencoes(d.caminho).pendentes()
    assert len(pend) == 1
    assert pend[0].estado == "indeterminada", (
        "marcou como 'falhou' sem consultar o historico — pode ter "
        "executado e fechado")
    assert "sem posicao aberta" in (s.ultimo_erro or "")

def test_consulta_indisponivel_nao_presume_nada(tmp_path):
    app, s, d = _cenario(tmp_path, None)
    _revisa_intencoes_pendentes(app)

    assert "indisponivel" in (s.estado_indeterminado or {}).get("motivo", "")
    assert "Conferir a mao" in (s.ultimo_erro or "")
    assert len(DiarioDeIntencoes(d.caminho).pendentes()) == 1

def test_sem_pendentes_mas_com_posicao_aberta_marca_indeterminado(tmp_path):
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)

    s = Sessao()
    app = App(Decidir(d, Executor([])), s)
    assert _revisa_intencoes_pendentes(app) == []
    assert s.ultimo_erro is None
    assert s.estado_indeterminado is None

def test_sem_pendentes_com_posicao_orfa_nao_deixa_passar(tmp_path):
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
    class DiarioQuebrado:
        def pendentes(self):
            raise OSError("disco solto")

    s = Sessao()
    app = App(Decidir(DiarioQuebrado(), Executor([])), s)
    assert _revisa_intencoes_pendentes(app) == []
