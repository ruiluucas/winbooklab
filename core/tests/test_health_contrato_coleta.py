from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

_ESPEC = importlib.util.spec_from_file_location(
    "health_core", RAIZ / "scripts" / "health_core.py")
health = importlib.util.module_from_spec(_ESPEC)
_ESPEC.loader.exec_module(health)

def _dados(**coleta):
    base = {"n_tick": 100, "n_snap": 50, "tick_ok": True, "book_ok": True,
            "idade_tick_s": 0.5, "idade_book_s": 0.5}
    base.update(coleta)
    return {"coleta": base,
            "stats": {"n": 0, "total": 0.0, "mediana": None, "acerto": None}}

def test_le_idade_de_coleta():
    ok, motivo = health.avaliar(_dados())
    assert ok, f"reprovou com a coleta saudável: {motivo}"

def test_tick_chegando_com_stats_vazio_passa():
    ok, motivo = health.avaliar(_dados(n_tick=33807, idade_tick_s=0.9))
    assert ok, (
        f"disse '{motivo}' com 33.807 ticks chegando — lendo o lugar errado")

def test_idade_alta_reprova():
    ok, motivo = health.avaliar(_dados(idade_tick_s=30.0))
    assert not ok
    assert "sem atualizar" in motivo

def test_tick_nunca_chegou_reprova():
    ok, motivo = health.avaliar(_dados(idade_tick_s=None,
                                       idade_book_s=None))
    assert not ok
    assert "nenhum tick" in motivo

def test_book_ausente_reprova():
    ok, motivo = health.avaliar(_dados(idade_book_s=None))
    assert not ok
    assert "book" in motivo

def test_tick_ok_false_reprova():
    ok, motivo = health.avaliar(_dados(tick_ok=False))
    assert not ok
    assert "tick_ok=false" in motivo

def test_compatibilidade_com_stats_antigo():
    ok, _ = health.avaliar({
        "stats": {"idade_tick_s": 0.5, "idade_book_s": 0.5},
    })
    assert ok, "quebrou o fallback para o formato antigo"
