from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from wbl_research.mercado.copia import (  # noqa: E402
    LeituraInvalida,
    colunas_por_stride,
    copia_binaria,
    decodifica_colunas,
)

DSN = os.environ.get("WBL_RESEARCH_DSN")

pytestmark = pytest.mark.skipif(
    not DSN, reason="WBL_RESEARCH_DSN nao definido: teste precisa do banco")

SQL = ("SELECT ts, time_msc, bid, ask, last, volume, lado_inferido FROM tick "
       "ORDER BY time_msc, ts, bid, lado_inferido LIMIT 5000")

@pytest.fixture(scope="module")
def caminhos():
    import psycopg
    with psycopg.connect(DSN, autocommit=True) as c, c.cursor() as cur:
        cur.execute(SQL)
        linhas = cur.fetchall()
        raw = copia_binaria(cur, SQL)
    return linhas, raw

def test_decoder_rapido_igual_ao_fetchall(caminhos):
    linhas, raw = caminhos
    cols = colunas_por_stride(raw)

    assert len(cols["time_msc"]) == len(linhas), (
        f"{len(cols['time_msc'])} linhas decodificadas vs {len(linhas)} do "
        f"fetchall. O decoder perdeu ou inventou linha.")

    for i in range(0, len(linhas), 137):
        ts, msc, bid, ask, last, vol, lado = linhas[i]
        assert cols["time_msc"][i] == msc, f"time_msc difere na linha {i}"
        assert cols["bid"][i] == pytest.approx(bid), f"bid difere em {i}"
        assert cols["ask"][i] == pytest.approx(ask), f"ask difere em {i}"
        assert cols["last"][i] == pytest.approx(last), f"last difere em {i}"
        assert cols["volume"][i] == pytest.approx(vol), f"volume difere em {i}"
        assert cols["lado"][i] == lado, f"lado difere em {i}"

def test_primeira_e_ultima_linha(caminhos):
    linhas, raw = caminhos
    cols = colunas_por_stride(raw)

    assert cols["time_msc"][0] == linhas[0][1]
    assert cols["time_msc"][-1] == linhas[-1][1]
    assert cols["lado"][0] == linhas[0][6]
    assert cols["lado"][-1] == linhas[-1][6]

def test_decoder_lento_igual_ao_rapido(caminhos):
    linhas, raw = caminhos
    rapido = colunas_por_stride(raw)
    lento = decodifica_colunas(raw)

    assert len(lento) == 7
    assert len(lento[1]) == len(linhas)
    for i in (0, 1, 2, len(linhas) // 2, len(linhas) - 1):
        msc = int.from_bytes(lento[1][i], "big", signed=True)
        assert msc == rapido["time_msc"][i], f"divergem na linha {i}"

def test_assinatura_errada_levanta():
    with pytest.raises(LeituraInvalida):
        colunas_por_stride(b"nao sou pgcopy")

def test_sem_contagem_na_linha_zero(caminhos):
    linhas, raw = caminhos
    ncampos = int.from_bytes(raw[19:21], "big")
    assert ncampos == 7
    primeiro_len = int.from_bytes(raw[21:25], "big", signed=True)
    assert primeiro_len == 8, (
        f"esperado len=8 (bigint) nos 4 bytes após ncampos, veio "
        f"{primeiro_len}. Se for 7, alguém passou a assumir contagem na "
        f"linha 0 — o psycopg omite essa contagem.")
