from __future__ import annotations

import datetime
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))
sys.path.insert(0, str(RAIZ / "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import pytest  # noqa: E402

import escala_horizonte_v2 as E  # noqa: E402

BASE = 167_000.0

def _serie(n: int = 2400, passo_s: int = 1) -> pd.DataFrame:
    ts = [datetime.datetime(2026, 12, 8, 9, 30, tzinfo=datetime.timezone(
        datetime.timedelta(hours=-3))) + datetime.timedelta(seconds=i * passo_s)
          for i in range(n)]
    mid = BASE + np.arange(n, dtype=float) * passo_s
    return pd.DataFrame({"mid": mid}, index=pd.DatetimeIndex(ts, name="ts"))

def _intervalos(s: pd.DataFrame, ev: list[dict], alvo, stop, hor) -> list[tuple]:
    tr = E.mede_eventos(s, ev, alvo, stop, hor)

    ivs = []
    k = 0
    ocupado = None
    for e in ev:
        if k >= len(tr):
            break
        if ocupado is not None and e["ts"] <= ocupado:
            continue
        r = E.mede_h(s, e["i"], e["direcao"], alvo, stop, hor)
        if r is None:
            continue
        _bruto, i_saida = r
        ts_out = s.index[min(i_saida, len(s) - 1)]
        ivs.append((e["ts"], ts_out))
        ocupado = ts_out
        k += 1
    return ivs

def _eventos_cada(s: pd.DataFrame, passo: int) -> list[dict]:
    ev = []
    for i in range(0, len(s) - 1, passo):
        ev.append({"ts": s.index[i], "i": i, "direcao": 1 if (i // passo) % 2 == 0 else -1})
    return ev

@pytest.mark.parametrize("hor", [240, 600, 900, 1800])
def test_nenhuma_sobreposicao_em_nenhum_horizonte(hor):
    s = _serie(2400)
    ev = _eventos_cada(s, passo=5)
    tr = E.mede_eventos(s, ev, 50, 25, hor)
    ivs = _intervalos(s, ev, 50, 25, hor)

    assert len(tr) > 1, "sem trades não prova nada"

    span = (s.index[-1] - s.index[0]).total_seconds()
    dur_tipica = min(hor, 50 * 5)
    max_plausivel = int(span / max(dur_tipica, 1)) + 2
    assert len(tr) <= max_plausivel * 12, (
        f"{len(tr)} trades em {span:.0f}s com trade de ~{dur_tipica}s: sem a "
        f"trava de posição sairia ~1 trade por sinal (havia {len(ev)}). "
        f"Max plausível com trava: ~{max_plausivel}")

    for k in range(1, len(ivs)):
        entrada, saida_anterior = ivs[k][0], ivs[k - 1][1]
        assert entrada >= saida_anterior, (
            f"SOBREPOSIÇÃO no horizonte {hor}s: trade {k} entra em "
            f"{entrada} enquanto o anterior só sai em {saida_anterior} "
            f"({(entrada - saida_anterior).total_seconds():.0f}s de overlap)")

def test_sinal_no_instante_da_saida_e_descartado():
    s = _serie(600)
    ev = [
        {"ts": s.index[0], "i": 0, "direcao": 1},
        {"ts": s.index[50], "i": 50, "direcao": 1},
    ]
    tr = E.mede_eventos(s, ev, 50, 25, 240)
    assert len(tr) == 1, (
        f"esperava 1 trade, veio {len(tr)}: com `<` em vez de `<=` o sinal que "
        f"cai NO instante da saída ({s.index[50]}) é aceito e abre posição "
        f"sobre a anterior — é a sobreposição que o teste tem de pegar")

def test_horizonte_longo_nao_vaza_para_o_trade_seguinte():
    s = _serie(4000)
    ev = _eventos_cada(s, passo=60)
    ev = [{**e, "direcao": 1} for e in ev]
    ivs = _intervalos(s, ev, 5000, 5000, 1800)

    for k in range(1, len(ivs)):
        dur = (ivs[k - 1][1] - ivs[k - 1][0]).total_seconds()
        assert dur == pytest.approx(1800, abs=1), (
            "sem barreira tocada o trade tem de ficar aberto o horizonte todo")
        assert ivs[k][0] >= ivs[k - 1][1]

def test_o_script_roda_a_partir_de_uma_data_cli():
    from importlib import import_module
    import inspect

    src = inspect.getsource(E.principal)
    assert '"--data"' in src, (
        "sem `--data` o script só roda o dia fixo — não serve para o pregão novo")
    assert "a.data" in src
    assert E.DIA_PADRAO == "2026-12-08"
