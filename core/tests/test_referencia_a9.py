from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI.parent / "python"))

from winbookcore.dominio import a9, parametros as P  # noqa: E402

REFERENCIA = {
    "2026-11-16": (474, 95.0, 67.0),
    "2026-11-18": (340, 100.0, 70.0),
}

TOL_PREOC = 0.06
TOL_PERN = 0.02

def _snaps(dia):
    try:
        import psycopg2
    except ImportError:
        pytest.skip("psycopg2 ausente")
    env = Path(__file__).resolve().parents[2] / ".env"
    senha = None
    if env.exists():
        for linha in env.read_text().splitlines():
            if linha.startswith("DB_PASSWORD="):
                senha = linha.split("=", 1)[1].strip()
                break
    if not senha:
        pytest.skip("DB_PASSWORD ausente no .env")
    try:
        cn = psycopg2.connect(host="127.0.0.1", port=5435, user="postgres",
                              dbname="mercado", password=senha, connect_timeout=3)
    except Exception as e:
        pytest.skip(f"banco indisponivel: {e}")
    cur = cn.cursor()
    cur.execute("""
        WITH s AS (
          SELECT ts, max(CASE WHEN lado=2 THEN preco END) b,
                     min(CASE WHEN lado=1 THEN preco END) a
          FROM book WHERE ts::date = %s GROUP BY ts
        ) SELECT (b+a)/2.0 FROM s
          WHERE b IS NOT NULL AND a IS NOT NULL ORDER BY ts""", (dia,))
    mids = [r[0] for r in cur.fetchall()]
    cn.close()
    if not mids:
        pytest.skip(f"sem dados para {dia}")
    return mids

@pytest.mark.parametrize("dia", sorted(REFERENCIA))
def test_pernadas_e_percentis_nao_mudam(dia):
    n_ref, p60_ref, p30_ref = REFERENCIA[dia]
    mids = _snaps(dia)

    pern = a9.zigzag(mids, P.FILTRO_ZIG)
    n = len(pern)
    assert n > 0, f"{dia}: zigzag nao encontrou nenhuma pernada — o filtro esta errado"

    assert abs(n - n_ref) <= n_ref * TOL_PERN, (
        f"{dia}: {n} pernadas, referencia {n_ref}. "
        f"Zigzag ou FILTRO_ZIG mudou.")

    p60 = a9.pct(pern, P.ALVO_PCT)
    p30 = a9.pct(pern, P.STOP_PCT)

    assert abs(p60 - p60_ref) <= p60_ref * TOL_PREOC, (
        f"{dia}: p60={p60:.1f}, referencia {p60_ref:.0f}. "
        f"ALVO_PCT mudou, ou a distribuicao de pernadas mudou.")
    assert abs(p30 - p30_ref) <= p30_ref * TOL_PREOC, (
        f"{dia}: p30={p30:.1f}, referencia {p30_ref:.0f}. "
        f"STOP_PCT mudou, ou a distribuicao de pernadas mudou.")

def test_zigzag_nao_degenera_em_serra():
    serra = []
    for i in range(40):
        serra.extend([170000.0, 170050.0, 170100.0, 170050.0, 170000.0])
    pern = a9.zigzag(serra, P.FILTRO_ZIG)
    assert len(pern) > 10, (
        f"zigzag devolveu {len(pern)} pernadas numa serra de 100 pts — "
        f"o defeito `tend=0` voltou?")

def test_constantes_do_a9():
    assert P.ALVO_PCT == 60, "ALVO_PCT mudou: o A9 medido usava p60"
    assert P.STOP_PCT == 30, "STOP_PCT mudou: o A9 medido usava p30"
    assert P.FILTRO_ZIG == 50, "FILTRO_ZIG mudou: o A9 medido usava 50"
    assert P.CAMPO == 10, "CAMPO mudou: o A9 medido usava 10 pts da borda"
    assert P.CUSTO == pytest.approx(10.06, abs=1e-9), (
        f"CUSTO mudou para {P.CUSTO}. Esperado 10,06 = "
        f"{P.SPREAD_PTS} spread + {P.EMOL_PTS} emol + "
        f"{P.CORRETAGEM_PTS} corretagem + {P.SLIPPAGE_PTS} slippage")
    assert P.CUSTO == (P.SPREAD_PTS + P.EMOL_PTS + P.CORRETAGEM_PTS
                       + P.SLIPPAGE_PTS), "CUSTO divergiu da soma das parcelas"
    assert P.PERNADAS_MIN == 8, "PERNADAS_MIN mudou"
