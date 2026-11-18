"""Compara as 4 combinacoes de (zonas, filtro de agressao) nas duas sessoes.

A pergunta: "o filtro 1.5x de agressao e a janela curta de zonas — que entraram
no core mas nunca estiveram no codigo que mediu +1.595 — custam quanto?"

    A. zonas do DIA  x  sem filtro 1.5x   -> deve reproduzir a referencia
    B. zonas do DIA  x  com filtro 1.5x   -> custo isolado do filtro
    C. zonas CURTAS  x  sem filtro 1.5x   -> custo isolado da janela
    D. zonas CURTAS  x  com filtro 1.5x   -> o que o core faz hoje

Uso:
    python scripts/auditoria/compara_variantes.py
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from winbookcore.dominio import a9  # noqa: E402
import backtest_a9 as bt  # noqa: E402

SESSOES = ["2026-11-16", "2026-11-18"]
_zonas_original = bt.zonas_tempo


def zonas_dia(mids, ts_list, **kw):
    return _zonas_original(mids, ts_list, **kw)


def zonas_curta(mids, ts_list, **kw):
    n = 6000                      # janela de 14 min, como o core usa hoje
    return _zonas_original(mids[-n:], ts_list[-n:], **kw)


def roda(dia, modo_zonas, com_filtro):
    """Roda uma variante. Devolve estatisticas agregadas."""
    bt.zonas_tempo = zonas_dia if modo_zonas == "dia" else zonas_curta
    original = a9.FATOR_AGRESSAO
    a9.FATOR_AGRESSAO = original if com_filtro else None
    try:
        snaps = bt.carrega_mids(dia)
        ticks = bt.carrega_ticks(dia)
        trades, _aberta, meta = bt.roda_ref_origem(
            dia, snaps, ticks, passo=60, zz=a9.zigzag)
        pnls = [t["pnl"] for t in trades]
        n = len(pnls)
        return {
            "n": n,
            "total": sum(pnls),
            "mediana": a9.pct(pnls, 50) if pnls else 0.0,
            "acerto": (sum(1 for x in pnls if x > 0) / n * 100) if n else 0.0,
            "p60": meta.get("p60"),
            "p30": meta.get("p30"),
        }
    finally:
        a9.FATOR_AGRESSAO = original
        bt.zonas_tempo = _zonas_original


def main():
    print(f"{'sessao':<12} {'zonas':<7} {'1.5x':<6} {'n':>4} {'total':>10} {'mediana':>9} {'acerto':>7}  p60/p30")
    print("-" * 78)
    for dia in SESSOES:
        for modo in ("dia", "curta"):
            for filtro in (False, True):
                try:
                    r = roda(dia, modo, filtro)
                    print(f"{dia:<12} {modo:<7} {'sim' if filtro else 'nao':<6} "
                          f"{r['n']:>4} {r['total']:>10.1f} {r['mediana']:>9.1f} "
                          f"{r['acerto']:>6.1f}%  {r['p60']:.0f}/{r['p30']:.0f}")
                except Exception as e:
                    print(f"{dia:<12} {modo:<7} {'sim' if filtro else 'nao':<6} ERRO: {e}")


if __name__ == "__main__":
    main()
