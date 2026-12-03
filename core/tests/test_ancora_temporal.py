"""Âncora temporal: relógio UTC, não timestamp do último tick.

POR QUE (03/12/2026 — medido com mercado aberto)
    `exposed_agora_servidor` devolvia `symbol_info_tick.time`, que é:

      a) o timestamp do ÚLTIMO NEGÓCIO, não o relógio atual
      b) em UTC, enquanto o resto do sistema pensa em horário local

    Medição que expôs o defeito:
        tick.time    = 1796288945 -> 06:09:05 (lido como local)
        time.gmtime  = 09:09:05
        relógio local= 09:09:05
        defasagem    = 10.800 s (3 h exatas)

    Com a janela `agora - 1 s` 3 h no futuro em relação aos ticks, o MT5
    devolvia 0 negócios. A fita parou e nada reportou erro.

    Testar sem MT5 é possível porque a regra é pura: decide entre o relógio
    e o tick a partir dos dois números.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.adaptadores.mt5 import FonteMT5, ExecutorMT5  # noqa: E402


class ClienteFalso:
    """Imita `ClienteMT5` no que o `agora_servidor` consome."""

    def __init__(self, agora=None, erro=False):
        self._agora = agora
        self._erro = erro
        self.chamadas: list[str] = []

    def agora_servidor(self):
        self.chamadas.append("agora_servidor")
        if self._erro:
            raise ConnectionError("ponte caiu")
        return self._agora

    def tick(self):
        self.chamadas.append("tick")
        # Se o adaptador voltar a usar o tick, este teste acusa.
        return {"time": 1796288945, "bid": 1.0, "ask": 2.0}


def _fonte(cliente):
    return FonteMT5.__new__(FonteMT5).__class__.__call__ if False else cliente


def test_usa_agora_servidor_da_ponte():
    c = ClienteFalso(agora=1796299745)
    f = FonteMT5.__new__(FonteMT5)
    f._c = c
    f.simbolo = "WINZ26"
    assert f.agora_servidor() == 1796299745
    assert "agora_servidor" in c.chamadas


def test_NAO_usa_timestamp_do_tick():
    """O tick pode estar horas atrás; usá-lo recua a janela para o vazio."""
    c = ClienteFalso(agora=1796299745)
    f = FonteMT5.__new__(FonteMT5)
    f._c = c
    f.simbolo = "WINZ26"
    agora = f.agora_servidor()

    assert agora == 1796299745, (
        f"usou o timestamp do tick ({1796288945}) em vez do relógio — "
        f"10.800 s de defasagem, e a janela busca onde nao ha negocio")
    assert "tick" not in c.chamadas, (
        "chamou tick() para saber a hora: o tick é do NEGÓCIO, não do relógio")


def test_ponte_fora_devolve_zero():
    """Zero é "não sei" — quem chama decide o fallback, não se inventa hora."""
    f = FonteMT5.__new__(FonteMT5)
    f._c = ClienteFalso(erro=True)
    f.simbolo = "WINZ26"
    assert f.agora_servidor() == 0


def test_ponte_devolve_none_tambem_e_zero():
    f = FonteMT5.__new__(FonteMT5)
    f._c = ClienteFalso(agora=None)
    f.simbolo = "WINZ26"
    assert f.agora_servidor() == 0


def test_ponte_devolve_lixo_nao_quebra():
    f = FonteMT5.__new__(FonteMT5)
    f._c = ClienteFalso(agora="abc")
    f.simbolo = "WINZ26"
    assert f.agora_servidor() == 0


def test_executor_tambem_delega():
    """`ExecutorMT5` não tem `agora_servidor` — e não precisa.

    Registrado aqui para não alguém "consertar" adicionando uma segunda
    implementação da regra de relógio no executor.
    """
    assert not hasattr(ExecutorMT5, "agora_servidor")
