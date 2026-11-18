"""Mede o custo do filtro 1.5x e da janela curta de zonas NO CORE (motor real).

Contexto: o `04-HIPOTESES.md` descreve o filtro `agressao >= 1.5x o lado oposto`
como parte da hipotese A9. Mas o codigo que mediu +1.595 nunca aplicou esse
filtro — ele entra no core e reduz a contagem de trades de 55 para 13.

Este script roda o MOTOR de producao com e sem o filtro, e com zonas do dia e
zonas curtas, para atribuir o custo a cada mudanca isoladamente.

Uso:
    python scripts/auditoria/custo_filtro_core.py
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from winbookcore.dominio import a9  # noqa: E402
from winbookcore.dominio import parametros as P  # noqa: E402
import backtest_a9 as bt  # noqa: E402

SESSOES = ["2026-11-16", "2026-11-18"]


def roda(dia, fator, zonas_curta):
    """Roda o motor SessaoA9 com parametro alterado. Devolve stats."""
    orig_fator = P.FATOR_AGRESSAO
    orig_bt = bt.zonas_tempo
    P.FATOR_AGRESSAO = fator
    a9.FATOR_AGRESSAO = fator

    if zonas_curta:
        def zc(mids, ts_list, **kw):
            return orig_bt(mids[-6000:], ts_list[-6000:], **kw)
        bt.zonas_tempo = zc
    try:
        snaps = bt.carrega_mids(dia)
        ticks = bt.carrega_ticks(dia)
        trades, _aberta, meta = bt.roda_motor(
            dia, snaps, ticks, filtro=P.FILTRO_ZIG, custo=P.CUSTO)
        pnls = [t["pnl"] for t in trades]
        n = len(pnls)
        return {
            "n": n,
            "total": sum(pnls),
            "mediana": a9.pct(pnls, 50) if pnls else 0.0,
            "acerto": (sum(1 for x in pnls if x > 0) / n * 100) if n else 0.0,
        }
    finally:
        P.FATOR_AGRESSAO = orig_fator
        a9.FATOR_AGRESSAO = orig_fator
        bt.zonas_tempo = orig_bt


def main():
    print(f"{'sessao':<12} {'zonas':<7} {'fator':<6} {'n':>4} {'total':>10} {'mediana':>9} {'acerto':>7}")
    print("-" * 62)
    for dia in SESSOES:
        for curta in (False, True):
            for fator in (1.0, 1.5):
                try:
                    r = roda(dia, fator, curta)
                    print(f"{dia:<12} {'curta' if curta else 'dia':<7} {fator:<6.1f} "
                          f"{r['n']:>4} {r['total']:>10.1f} {r['mediana']:>9.1f} {r['acerto']:>6.1f}%")
                except Exception as e:
                    print(f"{dia:<12} {'curta' if curta else 'dia':<7} {fator:<6.1f} ERRO: {e}")


if __name__ == "__main__":
    main()
