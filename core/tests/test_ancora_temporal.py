from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.adaptadores.mt5 import FonteMT5, ExecutorMT5  # noqa: E402

class ClienteFalso:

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
    assert not hasattr(ExecutorMT5, "agora_servidor")
