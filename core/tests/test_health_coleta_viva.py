from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]

def _carrega():
    caminho = RAIZ / "scripts" / "health_core.py"
    spec = importlib.util.spec_from_file_location("health_core", caminho)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod

def test_socket_aberto_com_coleta_parada_reprova():
    h = _carrega()
    h.IDADE_MAX_S = 10.0
    dados = {"stats": {"idade_tick_s": 900.0, "idade_book_s": 900.0,
                       "tick_ok": False, "book_ok": False}}
    ok, motivo = h.avaliar(dados)
    assert ok is False
    assert "sem atualizar" in motivo, motivo

def test_coleta_viva_aprova():
    h = _carrega()
    h.IDADE_MAX_S = 10.0
    dados = {"stats": {"idade_tick_s": 0.4, "idade_book_s": 0.9,
                       "tick_ok": True, "book_ok": True}}
    ok, motivo = h.avaliar(dados)
    assert ok is True, motivo

def test_nunca_recebeu_reprova_mesmo_recente():
    h = _carrega()
    dados = {"stats": {"idade_tick_s": None, "idade_book_s": None}}
    ok, motivo = h.avaliar(dados)
    assert ok is False
    assert "nunca" in motivo or "nenhum" in motivo, motivo

def test_um_canal_morto_basta_para_reprovar():
    h = _carrega()
    h.IDADE_MAX_S = 10.0
    dados = {"stats": {"idade_tick_s": None, "idade_book_s": 0.5,
                       "tick_ok": False, "book_ok": True}}
    ok, motivo = h.avaliar(dados)
    assert ok is False
    assert "tick" in motivo, motivo

def test_limite_vem_do_operador_nao_do_codigo():
    h = _carrega()
    dados = {"stats": {"idade_tick_s": 10.0, "idade_book_s": 10.0,
                       "tick_ok": True, "book_ok": True}}
    h.IDADE_MAX_S = 60.0
    assert h.avaliar(dados)[0] is True
    h.IDADE_MAX_S = 5.0
    assert h.avaliar(dados)[0] is False

def test_limite_nao_contradiz_o_core():
    from winbookcore.aplicacao.coletar_snapshot import LIMITE_S as limite_do_core

    h = _carrega()
    padrao_do_health = h.IDADE_MAX_S
    assert padrao_do_health <= 3 * limite_do_core, (
        f"health tolera {padrao_do_health}s mas o core se declara degradado "
        f"em {limite_do_core}s — o health estaria mentindo por "
        f"{padrao_do_health - limite_do_core:.0f}s")

