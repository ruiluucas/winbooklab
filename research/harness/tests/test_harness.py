from __future__ import annotations

"""Testes da regua unica (pytest). Rodar:

    cd research/harness && env -u PYTHONPATH ../../.venv/bin/python -m pytest -q tests/test_harness.py

Cobre: API (assinatura, validacao h/custo), LODO/purga/embargo, custo
2.5/7.5, t cluster (G-1), WCB (G<=20), B0/B1/B2, DSR/MinBTL/PBO, ledger
(append-only, IDs, global) e a validacao em ruido.
"""

import csv
import math
import os
import sys

import numpy as np
import pytest

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from harness import avaliar as A  # noqa: E402
from harness import baselines as B  # noqa: E402
from harness import deflacao as D  # noqa: E402
from harness import ledger, util  # noqa: E402
from harness.tests import validacao_ruido as VR  # noqa: E402

DIAS = ["08", "09", "10", "11", "14"]


def _sint(n=1000, seed=0, edge=0.0):
    """n tem de ser multiplo de 5 (5 dias iguais, 200 obs cada)."""
    assert n % 5 == 0
    k = n // 5
    rng = np.random.default_rng(seed)
    d = np.repeat(np.asarray(DIAS), k)
    t0 = np.concatenate([np.sort(rng.uniform(1000 * j, 14000.0, k))
                         for j in range(5)])
    s = rng.normal(0, 1, n)
    a = edge * s + rng.normal(0, 5, n)
    return s, a, d, t0


def test_assinatura_e_validacao():
    s, a, d, t0 = _sint()
    r = A.avaliar(s, a, 5, 2.5, dias=d, t0=t0, gravar=False)
    for k in ("n_eventos", "n_dias", "dias_positivos", "ic_spearman", "bruto_mean",
              "liq_passivo_mean", "liq_ativo_mean", "ic_t", "ic_df", "ic_p_wild",
              "p1", "p2", "passou", "lds"):
        assert k in r
    with pytest.raises(ValueError):
        A.avaliar(s, a, 7, 2.5, dias=d, gravar=False)
    # 2.56/7.56 sao a regua OFICIAL (alinhada com sanitizacao.py); 2.5/7.5
    # continuam aceitos (fase 1). Valor fora de CUSTOS_VALIDOS -> ValueError.
    A.avaliar(s, a, 5, 2.56, dias=d, gravar=False)
    A.avaliar(s, a, 5, 7.56, dias=d, gravar=False)
    with pytest.raises(ValueError):
        A.avaliar(s, a, 5, 3.0, dias=d, gravar=False)
    with pytest.raises(ValueError):
        A.avaliar(s, a, 5, 2.5, dias=d, t0=t0[:-1], gravar=False)


def test_custo_exato():
    s, a, d, t0 = _sint(seed=1)
    r = A.avaliar(s, a, 15, 7.56, dias=d, t0=t0, gravar=False)
    assert abs((r["bruto_mean"] - r["liq_passivo_mean"]) - util.CUSTO_PASSIVO) < 1e-9
    assert abs((r["bruto_mean"] - r["liq_ativo_mean"]) - util.CUSTO_ATIVO) < 1e-9
    # o custo pedido (2.56 ou 7.56) e' aplicado em liq_passivo/liq_ativo
    r2 = A.avaliar(s, a, 15, util.CUSTO_PASSIVO, dias=d, t0=t0, gravar=False)
    assert abs((r2["bruto_mean"] - r2["liq_passivo_mean"]) - util.CUSTO_PASSIVO) < 1e-9


def test_lodo_e_purga():
    d = np.repeat(np.asarray(DIAS), 100)
    tt = np.concatenate([np.arange(100) * 10.0 for _ in range(5)])
    fold = A._lodo_blocos(d, tt, np.ones(len(d), dtype=bool))
    assert len(fold) == 5
    for k, te, tr in fold:
        assert (d[te] == k).all()
        assert (d[tr] != k).all()
        # purga: treino do mesmo dia (se houver) a >= 300 s do teste
        if len(tr):
            m = d[tr] == k
            assert not m.any()


def test_t_cluster():
    rng = np.random.default_rng(2)
    dias = np.repeat(np.array(DIAS), 100)
    x = rng.normal(0.5, 1.0, 500)
    c = util.cluster_t(x, dias)
    assert c["n_clusters"] == 5
    assert c["df"] == 4
    assert c["se_cluster"] > 0
    assert c["t"] > 2.0
    w = util.wild_cluster_bootstrap(x, dias, n_boot=200, seed=1)
    assert 0.0 < w["p_wild"] < 0.2
    # WCB com G>20 devolve nan/aviso
    w2 = util.wild_cluster_bootstrap(rng.normal(0, 1, 3000),
                                     np.repeat(np.arange(30), 100), n_boot=10)
    assert math.isnan(w2["p_wild"]) and "G>20" in w2["aviso"]


def test_ruido_nulo_nao_acusa():
    rng = np.random.default_rng(5)
    d = np.repeat(np.array(DIAS), 2000)
    t0 = np.concatenate([np.sort(rng.uniform(0, 14000, 2000)) for _ in range(5)])
    s = rng.normal(0, 1, 10000)
    a = rng.normal(0, 5, 10000)
    r = A.avaliar(s, a, 15, 2.5, dias=d, t0=t0, gravar=False)
    assert r["p1"] is False
    assert r["p2"] is False
    assert abs(r["ic_t"]) < 3.0


def test_baselines():
    rng = np.random.default_rng(7)
    n = 10000
    d = np.repeat(np.array(DIAS), 2000)
    t0 = np.concatenate([np.sort(rng.uniform(0, 14000, 2000)) for _ in range(5)])
    s = rng.normal(0, 1, n)
    a = rng.normal(0, 5, n)
    b0 = B.baseline_b0(a, d, seed=3, n_rep=50)
    assert b0["n_rep"] == 50
    assert abs(b0["ic_medio"]) < 0.02
    bl = B.baselines(s, a, d, t0, seed=3, n_b0=50, n_b2=20)
    assert not bl["bate_b2"]
    assert bl["b2"]["n_rep"] == 20
    assert math.isfinite(bl["b1"]["ic_medio"])


def test_dsr_minbtl_pbo():
    assert D.n_particoes_cscv(16) == 12870
    rng = np.random.default_rng(9)
    assert D.dsr(rng.normal(0, 1, 4000), n_trials=60)["dsr"] < 0.95
    assert D.dsr(rng.normal(0.3, 1, 4000), n_trials=1)["dsr"] > 0.95
    sh = D.sh_esperado_max(1)
    assert sh == 0.0
    assert D.sh_esperado_max(60) > 2.0
    mb = D.min_btl(60, sr_hat=3.0, obs_por_ano=252)
    assert mb["sr0"] > 2.0 and mb["anos_min"] and mb["anos_min"] > 0
    # sr_hat abaixo do Sh[~] de 60 trials: nenhum T supera o ruido
    assert D.min_btl(60, sr_hat=0.1)["anos_min"] is None
    # PBO de ruido ~ 0.5 em media (semente com draw perto de 0.5)
    M = rng.normal(0, 1, (128, 16))
    pbo = D.pbo_cscv(M)
    assert pbo["n_particoes"] == 12870
    assert pbo["pbo"] > 0.3          # ruido: PBO alto (sem skill)
    M[:, 0] += 1.0
    assert D.pbo_cscv(M)["pbo"] < 0.05   # skill plantado: PBO baixo


def test_ledger_append_e_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(util, "TRIALS", str(tmp_path / "trials"))
    monkeypatch.setattr(ledger.util, "TRIALS", str(tmp_path / "trials"))
    monkeypatch.setattr(util, "TRIALS_GLOBAL", str(tmp_path / "trials_global.csv"))
    monkeypatch.setattr(ledger.util, "TRIALS_GLOBAL", str(tmp_path / "trials_global.csv"))
    s, a, d, t0 = _sint(seed=11)
    r1 = A.avaliar(s, a, 5, 2.5, dias=d, t0=t0, agente="A", hipotese="A1",
                   descricao="teste 1", seed=1)
    r2 = A.avaliar(s, a, 15, 7.5, dias=d, t0=t0, agente="A", hipotese="A1",
                   descricao="teste 2", seed=2)
    assert r1["ledger_id"] == "A-001"
    assert r2["ledger_id"] == "A-002"
    p = os.path.join(str(tmp_path / "trials"), "A.csv")
    with open(p, newline="") as fh:
        linhas = list(csv.DictReader(fh))
    assert len(linhas) == 2
    assert linhas[0]["id"] == "A-001" and linhas[0]["horizonte"] == "5"
    assert linhas[1]["custo"] == "7.5"
    assert os.path.exists(str(tmp_path / "trials_global.csv"))
    r3 = A.avaliar(s, a, 5, 2.5, dias=d, t0=t0, agente="B", hipotese="B1", seed=3)
    assert r3["ledger_id"] == "B-001"


def test_ledger_exige_agente_e_hipotese():
    s, a, d, t0 = _sint(seed=12)
    with pytest.raises(ValueError):
        A.avaliar(s, a, 5, 2.5, dias=d, t0=t0, gravar=True)


def test_validacao_ruido_curta():
    """Subconjunto rapido: 25 replicacoes de ruido; taxa de FP <= 8%."""
    out = VR.rodar(n_rep=25)
    assert out["p1_falso_positivo"] <= 2
    assert out["p2_falso_positivo"] <= 2
    assert abs(out["ic_medio"]) < 0.02
    vp = VR.validacao_dsr_pbo()
    assert vp["dsr_ge_095"] == 0
    assert vp["cscv_particoes"] == 12870


def test_dados_insuficientes():
    s = np.array([1.0] * 10)
    a = np.array([1.0] * 10)
    d = np.array(["08"] * 10)
    r = A.avaliar(s, a, 5, 2.5, dias=d, gravar=False)
    assert r["veredito_portoes"] == "DADOS INSUFICIENTES"
    assert not r["passou"]
