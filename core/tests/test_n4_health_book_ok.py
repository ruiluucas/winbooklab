from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SCRIPT = RAIZ / "scripts" / "health_core.py"

def _modulo():
    spec = importlib.util.spec_from_file_location("wbl_health_core", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["wbl_health_core"] = mod
    spec.loader.exec_module(mod)
    return mod

def _dados(**coleta_extra):
    coleta = {
        "n_tick": 100,
        "n_snap": 50,
        "tick_ok": True,
        "book_ok": True,
        "idade_tick_s": 0.3,
        "idade_book_s": 0.4,
    }
    coleta.update(coleta_extra)
    return {"coleta": coleta, "stats": {"n": 5, "total": 10, "mediana": 1.0,
                                        "acerto": 0.5}}

def test_n4_book_parado_reprova_o_health():
    mod = _modulo()
    ok, motivo = mod.avaliar(_dados(book_ok=False))

    assert ok is False, (
        "health respondeu SAUDÁVEL com `coleta.book_ok=false` — o book parou "
        "e o operador não é avisado. É o N4: a linha 127 relê `stats` no "
        "lugar do valor calculado na 107.")
    assert "book" in motivo.lower(), f"motivo não cita o book: {motivo!r}"

def test_n4_tick_parado_reprova_o_health():
    mod = _modulo()
    ok, motivo = mod.avaliar(_dados(tick_ok=False))

    assert ok is False, f"tick_ok=false passou como saudável: {motivo!r}"
    assert "tick" in motivo.lower(), motivo

def test_n4_tudo_certo_e_saudavel():
    mod = _modulo()
    ok, motivo = mod.avaliar(_dados())

    assert ok is True, f"alarme falso com a coleta sã: {motivo!r}"

def test_n4_book_velho_continua_reprovando():
    mod = _modulo()
    ok, motivo = mod.avaliar(_dados(idade_book_s=999.0))

    assert ok is False, "book com 999 s passou como saudável"
    assert "s" in motivo, motivo

def test_n4_stats_sem_book_ok_nao_vira_verdade_absoluta():
    mod = _modulo()
    dados = _dados(book_ok=False)
    dados["stats"]["book_ok"] = None

    ok, _ = mod.avaliar(dados)
    assert ok is False, (
        "com stats.book_ok=None o health aprovou; o veredito tem de vir da "
        "coleta, não do bloco do A9")
