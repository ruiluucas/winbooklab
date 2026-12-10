from __future__ import annotations

import os
import sys

import numpy as np
import pandas as pd
import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from motor_v2_microestrutura import (  # noqa: E402
    estruturas, estruturas_progressivas, percentil_progressivo,
)

def _ticks(precos, volumes):
    idx = pd.date_range("2026-11-23 10:00:00", periods=len(precos), freq="s",
                        tz="America/Sao_Paulo")
    return pd.DataFrame({"ts": idx, "last": precos, "volume": volumes},
                        index=idx)

def test_value_area_progressiva_nao_olha_o_futuro():
    precos = [100.0] * 10 + [110.0] * 10
    vol = [10.0] * 20
    tk = _ticks(precos, vol)

    poc_c, _, _ = estruturas_progressivas(tk)
    poc_curto, _, _ = estruturas_progressivas(tk.iloc[:12])

    assert poc_c.iloc[11] == poc_curto.iloc[11]

def test_value_area_progressiva_cresce_com_o_dado():
    precos = [100.0] * 5 + [120.0] * 100
    vol = [50.0] * 105
    tk = _ticks(precos, vol)

    poc_t, vah_t, val_t = estruturas_progressivas(tk)
    poc_fim, vah_fim, val_fim = estruturas(tk)

    assert poc_t.iloc[4] == pytest.approx(100.0)
    assert poc_t.iloc[-1] == pytest.approx(poc_fim)
    assert vah_t.iloc[-1] == pytest.approx(vah_fim)
    assert val_t.iloc[-1] == pytest.approx(val_fim)

def test_percentil_progressivo_e_causal():
    s = pd.Series(np.arange(1, 1001, dtype=float))
    p35 = percentil_progressivo(s, 35, min_obs=300)

    assert np.isfinite(p35.iloc[299])
    assert np.isfinite(p35.iloc[0]) is np.bool_(False)

    curto = percentil_progressivo(s.iloc[:501], 35, min_obs=300)
    assert p35.iloc[500] == pytest.approx(curto.iloc[500])

def test_percentil_progressivo_ignora_nao_positivo():
    s = pd.Series([0.0] * 400 + [1.0] * 400)
    p35 = percentil_progressivo(s, 35, min_obs=300)
    assert p35.iloc[-1] == pytest.approx(1.0)
