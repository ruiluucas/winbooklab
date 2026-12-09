"""`volPorSegundo` em décimos inteiros — o contrato tem de casar nos dois lados.

MEDIDO (09/12/2026)
    A lista é 69% do frame publicado (~300 segundos). Medido com valores do
    projeto:
        float  -> 7.321 B
        int×10 -> 6.718 B   (8,2% menor; ~5,7% do frame)
    A estimativa inicial de 30% era otimista — supunha mais casas decimais
    do que os dados reais têm. O número corrigido está no comentário do
    código, não só aqui.

MORDIDA
    Se o Python voltar a mandar float, `test_python_manda_inteiro` falha.
    Se o TS parar de dividir, `test_ts_divide` falha.
"""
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
    """Todo valor tem de ser int — é o que faz o app saber que é décimo."""
    v = _estado(ENTRADA)["volPorSegundo"]
    assert v == [[1765300000, 105, 32], [1765300001, 40, 77]]
    for _, c, vd in v:
        assert isinstance(c, int), f"compra {c} não é int"
        assert isinstance(vd, int), f"venda {vd} não é int"


def test_multiplicacao_nao_trunca() -> None:
    """10,5 → 105, não 105.0 nem 10 (truncamento perderia o decimal)."""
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
    """`epoch_s` continua inteiro em SEGUNDOS — só o volume vira décimo."""
    v = _estado(ENTRADA)["volPorSegundo"]
    assert v[0][0] == 1765300000
