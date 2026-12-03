"""Health da coleta: lê os campos de `coleta`, não os do A9.

POR QUE (03/12/2026 — alarme falso permanente)
    `avaliar()` lia `dados["stats"]["idade_tick_s"]`. Mas `stats` no contrato
    do WS é o do A9:

        stats = {"n": 0, "total": 0.0, "mediana": None, "acerto": None}

    Os campos de COLETA estão em `dados["coleta"]`. Resultado medido:

        coleta.n_tick   = 33.807
        coleta.idade_tick_s = 0.9     <- tick chegando normalmente
        stats.idade_tick_s  = None    <- o que o health lia

    E o container respondia "nenhum tick nem book recebido desde o boot"
    com a coleta perfeita, ficando `unhealthy` para sempre.

    Alarme falso permanente é PIOR que alarme nenhum: treina o operador a
    ignorar o vermelho. Quando houver falha de verdade, ninguém olha.
"""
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
    """Frame com a forma do contrato REAL: coleta separada de stats."""
    base = {"n_tick": 100, "n_snap": 50, "tick_ok": True, "book_ok": True,
            "idade_tick_s": 0.5, "idade_book_s": 0.5}
    base.update(coleta)
    return {"coleta": base,
            # stats é do A9 e NÃO tem os campos de coleta.
            "stats": {"n": 0, "total": 0.0, "mediana": None, "acerto": None}}


def test_le_idade_de_coleta():
    """O caso do incidente: stats sem os campos, coleta com eles."""
    ok, motivo = health.avaliar(_dados())
    assert ok, f"reprovou com a coleta saudável: {motivo}"


def test_tick_chegando_com_stats_vazio_passa():
    """A regressão exata: `stats` vazio não pode significar 'sem dado'."""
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
    """O veredito do core também vem de `coleta`."""
    ok, motivo = health.avaliar(_dados(tick_ok=False))
    assert not ok
    assert "tick_ok=false" in motivo


def test_compatibilidade_com_stats_antigo():
    """Se algum caminho publicar em `stats`, continua valendo."""
    ok, _ = health.avaliar({
        "stats": {"idade_tick_s": 0.5, "idade_book_s": 0.5},
    })
    assert ok, "quebrou o fallback para o formato antigo"
