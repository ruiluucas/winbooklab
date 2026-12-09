"""Teste do sinal do SHORT em exp_queue_reactive — roda sem banco.

O sinal é a parte mais fácil de inverter sem ninguém perceber: uma venda
"ganha" quando o preço CAI. Se o retorno fosse escrito como
`preco_saida - preco_entrada`, uma queda de 1,65 apareceria como −1,65 e a
estratégia pareceria catastrófica quando na verdade é lucrativa.

Este teste fixa 2 valores sintéticos e roda em CI sem DSN.
"""
from __future__ import annotations

import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import exp_queue_reactive as X  # noqa: E402


def _serie(mids):
    ns = np.arange(len(mids), dtype=np.int64) * 1_000_000_000
    return pd.DataFrame({"mid": np.asarray(mids, dtype=float)},
                        index=pd.to_datetime(ns, utc=True))


def test_short_ganha_quando_preco_cai() -> None:
    b = _serie([100.00, 98.35])          # queda de 1,65
    r = X.retorno(b, np.array([0]), 1, -1)
    assert np.isclose(r[0], +1.65), f"SHORT com queda 1,65 leu {r[0]}, esperado +1,65"


def test_short_perde_quando_preco_sobe() -> None:
    b = _serie([100.00, 101.65])         # alta de 1,65
    r = X.retorno(b, np.array([0]), 1, -1)
    assert np.isclose(r[0], -1.65), f"SHORT com alta 1,65 leu {r[0]}, esperado -1,65"


def test_long_ganha_quando_preco_sobe() -> None:
    b = _serie([100.00, 101.65])
    r = X.retorno(b, np.array([0]), 1, +1)
    assert np.isclose(r[0], +1.65), f"LONG com alta 1,65 leu {r[0]}, esperado +1,65"


def test_custo_passivo_e_2_56() -> None:
    assert X.CUSTO_PASSIVO == 2.56
    assert X.CUSTO_MERCADO == 7.56


if __name__ == "__main__":
    test_short_ganha_quando_preco_cai()
    test_short_perde_quando_preco_sobe()
    test_long_ganha_quando_preco_sobe()
    test_custo_passivo_e_2_56()
    print("4 testes do sinal/custo OK")
