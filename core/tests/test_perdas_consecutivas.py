"""Perdas consecutivas: contadas na sessão e usadas pelo limite.

POR QUE (02/12/2026 — lacuna declarada)
    `LimitesRisco.perdas_consecutivas_max` existia desde o começo e NINGUÉM
    preenchia `RetratoRisco.perdas_consecutivas`. A regra nunca disparava:
    um campo que dá sensação de proteção sem proteger nada.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from winbookcore.aplicacao.guardiao_risco import (  # noqa: E402
    MAGIC_WINBOOKLAB,
    GuardiaoDeRisco,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.risco import LimitesRisco  # noqa: E402

SIMB = "WINZ26"


# ---------------------------------------------------- contagem na sessão
def _sessao():
    return SessaoA9(SIMB, modo="paper")


def test_sequencia_comeca_em_zero():
    assert _sessao().perdas_consecutivas == 0


def test_zera_dia_limpa_a_sequencia():
    """Pausa é do DIA: pregão novo não pode abrir bloqueado por ontem."""
    s = _sessao()
    s.perdas_consecutivas = 5
    s.zera_dia()
    assert s.perdas_consecutivas == 0


# --------------------------------------------- guardião usa o número
class Conta:
    def __init__(self):
        self.ordens = []

    def posicoes(self, symbol=None):
        return []

    def negocios(self, de, ate, symbol=None):
        return []


def _guarda(conta, **lim):
    return GuardiaoDeRisco(conta, LimitesRisco(**lim), symbol=SIMB,
                           intervalo_s=0.0)


def test_tres_perdas_seguidas_bloqueiam_entrada():
    g = _guarda(Conta())
    d = g.avaliar(idade_dado_s=0.1, perdas_consecutivas=3)
    assert d["permitido"] is False
    assert "perdas_consecutivas" in d["regras"]
    assert d["zerar"] is False, (
        "pausa por sequencia nao e motivo para zerar posicao — so para "
        "parar de abrir")


def test_duas_perdas_ainda_permitem():
    g = _guarda(Conta())
    d = g.avaliar(idade_dado_s=0.1, perdas_consecutivas=2)
    assert d["permitido"] is True


def test_ganho_reinicia_a_sequencia_na_sessao():
    """A contagem volta a zero com um acerto — exercitando `_gerencia` de
    verdade, não simulando a regra.

    ARMADILHA QUE ESTE TESTE ACHOU: `alvo` abaixo do `CUSTO` (10,06 pts)
    dá P&L LÍQUIDO NEGATIVO mesmo batendo o alvo. Com `alvo=10` o "ganho"
    dava pnl=-0,1 e incrementava a sequência. Por isso aqui o alvo é
    realista (60 pts, como o percentil 60 de uma perna de 100).

    O sistema não tem defeito nisso — mas um teste com alvo artificial
    "provaria" a contagem errada.
    """
    s = _sessao()
    s.perdas_consecutivas = 2

    # Bate o ALVO (60 pts líquidos positivos).
    s.posicao = {"entrada": 100000.0, "direcao": 1, "alvo": 60.0,
                 "stop": 30.0, "alvoPreco": 100060.0,
                 "stopPreco": 99970.0, "abre": 0.0}
    ev = s._gerencia(100060.0)
    assert ev is not None and ev["pnl"] > 0, (
        f"o trade 'vencedor' deu pnl={ev and ev['pnl']} — alvo abaixo do "
        f"custo nao zera a sequencia de perdas")
    assert s.perdas_consecutivas == 0


def test_perda_incrementa_a_sequencia_na_sessao():
    s = _sessao()
    s.posicao = {"entrada": 100000.0, "direcao": 1, "alvo": 60.0,
                 "stop": 30.0, "alvoPreco": 100060.0,
                 "stopPreco": 99970.0, "abre": 0.0}
    ev = s._gerencia(99970.0)          # bate o STOP
    assert ev is not None and ev["pnl"] < 0
    assert s.perdas_consecutivas == 1


def test_limite_desligado_nao_bloqueia():
    """`perdas_consecutivas_max=None` desliga a regra de propósito."""
    g = GuardiaoDeRisco(Conta(), LimitesRisco(perdas_consecutivas_max=None),
                        symbol=SIMB, intervalo_s=0.0)
    d = g.avaliar(idade_dado_s=0.1, perdas_consecutivas=50)
    assert d["permitido"] is True
