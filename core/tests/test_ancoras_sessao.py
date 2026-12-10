from __future__ import annotations

import datetime
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))
sys.path.insert(0, str(RAIZ / "scripts"))

import gravar_ancoras as G  # noqa: E402

DIA = datetime.date(2026, 12, 8)

COMPLETO = {
    "session_price_settlement": 166_850.0,
    "session_close": 166_780.0,
    "session_open": 166_900.0,
    "session_price_limit_min": 158_000.0,
    "session_price_limit_max": 175_000.0,
    "session_volume": 1_234.0,
}

def test_a_ponte_expoe_os_campos_de_sessao():
    fonte = (RAIZ / "bridge" / "server.py").read_text(encoding="utf-8")
    for campo in ("session_price_settlement", "session_close"):
        assert f'"{campo}"' in fonte, (
            f"`bridge/server.py` não expõe `{campo}`. `monta_linha` gravaria "
            f"None todo dia e o ajuste do pregão se perderia para sempre.")

def test_monta_linha_extrai_todas_as_ancoras():
    linha = G.monta_linha("WINZ26", COMPLETO, DIA)
    assert linha["ajuste"] == 166_850.0
    assert linha["fechamento_anterior"] == 166_780.0
    assert linha["abertura"] == 166_900.0
    assert linha["limite_min"] == 158_000.0
    assert linha["limite_max"] == 175_000.0
    assert linha["chave_dia"] == DIA

def test_ausencia_e_zero_sao_coisas_diferentes():
    antiga = G.monta_linha("WINZ26", {"spread": 5}, DIA)
    assert antiga["ajuste"] is None, (
        "ponte sem o campo tem de virar None (NÃO COLETADO), nunca 0.0 — "
        "senão 'não perguntei' fica idêntico a 'o ajuste foi zero'")

    nova = G.monta_linha("WINF27", {"session_price_settlement": 0.0,
                                    "session_close": 0.0}, DIA)
    assert nova["ajuste"] == 0.0
    assert nova["ajuste"] is not None

def test_a_ddl_aceita_nulo_e_a_ponte_grava_nulo():
    fonte = (RAIZ / "scripts" / "gravar_ancoras.py").read_text(encoding="utf-8")
    assert "ajuste double precision," in fonte, (
        "`ajuste` precisa aceitar NULL — é assim que se distingue 'não "
        "coletado' de 'zero'")
    assert "ajuste double precision NOT NULL" not in fonte

def test_a_escrita_e_idempotente_por_dia():
    fonte = (RAIZ / "scripts" / "gravar_ancoras.py").read_text(encoding="utf-8")
    assert "ON CONFLICT (symbol, chave_dia) DO UPDATE" in fonte, (
        "sem upsert, a segunda gravação do dia (rotina pós-pregão, com o "
        "ajuste definitivo) falharia por chave duplicada ou ficaria ignorada")

def test_o_banco_tambem_cria_a_tabela():
    fonte = (RAIZ / "core" / "python" / "winbookcore" / "banco.py").read_text(
        encoding="utf-8")
    assert "CREATE TABLE IF NOT EXISTS sessao_ref" in fonte, (
        "a tabela tem de existir pelo DDL do banco também, não só pelo script")
