from __future__ import annotations

import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.aplicacao.publicar_estado import montar_estado  # noqa: E402

ENTRADA = [[1765300000, 10.5, 3.2], [1765300001, 4.0, 7.7]]

def _estado(vol):
    return montar_estado(None, {"zonas": [], "pernadas": 0, "alvo": None,
                                "stop": None, "posicao": None, "trades": [],
                                "stats": {"n": 0, "total": 0},
                                "sigma": None, "ativo": False,
                                "modo": "paper"},
                        (0, 0), {}, {}, vol_por_segundo=vol)

def test_python_manda_inteiro() -> None:
    v = _estado(ENTRADA)["volPorSegundo"]
    assert v == [[1765300000, 105, 32], [1765300001, 40, 77]]
    for _, c, vd in v:
        assert isinstance(c, int), f"compra {c} não é int"
        assert isinstance(vd, int), f"venda {vd} não é int"

def test_multiplicacao_nao_trunca() -> None:
    v = _estado([[1765300000, 10.4, 10.6]])["volPorSegundo"][0]
    assert v[1] == 104
    assert v[2] == 106

def test_zero_continua_zero() -> None:
    v = _estado([[1765300000, 0.0, 0.0]])["volPorSegundo"][0]
    assert v == [1765300000, 0, 0]

def test_lista_vazia_nao_quebra() -> None:
    assert _estado([])["volPorSegundo"] == []
    assert _estado(None)["volPorSegundo"] == []

def test_ts_segundos() -> None:
    v = _estado(ENTRADA)["volPorSegundo"]
    assert v[0][0] == 1765300000
