"""O schema do replay tem de bater com o que o app RENDERIZA.

Não com o que eu acho: com `app/data/replay/<dia funcional>/indice.json`.
Em 09/12/2026 o replay saiu com 75 trades no JSON e ZERO no gráfico, porque
`direcao` era string ("compra") em vez de número (-1/+1), `resultado` era
"gain"/"loss" em vez do motivo, e `ts_saida` não existia.
"""
from __future__ import annotations

import datetime
import json
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import exportar_replay_fluxo as E  # noqa: E402

#: dia que o app RENDERIZA — a fonte da verdade do schema
REFERENCIA = os.path.join(RAIZ, "app", "data", "replay", "20261123",
                          "indice.json")


def _trade_falso(direcao: int) -> dict:
    ts = datetime.datetime(2026, 12, 8, 10, 0, tzinfo=datetime.timezone(
        datetime.timedelta(hours=-3)))
    return {"bruto": 40.0, "motivo": "alvo", "mfe": 50.0, "mae": -10.0,
            "i_sai": 1, "direcao": direcao, "ts_sinal": ts,
            "ts_fill": ts + datetime.timedelta(seconds=2),
            "preco_fill": 167000.0, "nivel": 167000.0, "alvo": 40.0,
            "estado": 8}


def test_trade_tem_os_mesmos_campos_que_o_app_renderiza():
    """Compara com o replay de novembro, não com a memória."""
    if not os.path.exists(REFERENCIA):
        import pytest  # noqa: PLC0415
        pytest.skip("replay de referência ausente")
    with open(REFERENCIA, encoding="utf-8") as f:
        ref = json.load(f)["trades"][0]
    novo = E.trade_para_replay(_trade_falso(1), 1)

    faltando = set(ref) - set(novo)
    assert not faltando, (
        f"campos ausentes que o app usa: {faltando} — o trade é descartado "
        f"em silêncio (foi o que aconteceu com `ts_saida` em 09/12/2026)")


def test_direcao_e_numero_nao_string():
    """`direcao` é -1/+1. String "compra" faz o app descartar o trade."""
    for d in (1, -1):
        t = E.trade_para_replay(_trade_falso(d), 1)
        assert isinstance(t["direcao"], int), (
            f"direção veio {type(t['direcao']).__name__}; o app espera int")
        assert t["direcao"] == d


def test_resultado_e_o_motivo_da_saida():
    """"gain"/"loss" não existe no vocabulário do app."""
    for motivo in ("alvo", "stop", "tempo"):
        t = _trade_falso(1)
        t["motivo"] = motivo
        r = E.trade_para_replay(t, 1)
        assert r["resultado"] == motivo, (
            f"resultado={r['resultado']!r}; o app espera o motivo")


def test_ts_saida_presente_e_posterior_a_entrada():
    t = E.trade_para_replay(_trade_falso(1), 1)
    assert "ts_saida" in t
    assert t["ts_saida"] > t["ts_entrada"]
