"""Mede o efeito do filtro 1.5x sobre os numeros do A9, sem o motor completo.

Por que existe: o `roda_motor` do backtest_a9 é O(n*z) no `zona_vigente` e leva
~20 min por execucao. Aqui a pergunta e mais estreita e pode ser respondida
rapido: quantos episodios de borda sobrevivem ao filtro 1.5x, e o P&L deles
difere dos que sobrevivem so com comp>vend?

O modelo e o mesmo do `roda_ref_origem`: episodio de borda (>=8 snaps a <=CAMPO
de uma borda, 20-120s), alvo/stop = p60/p30 do dia, saida por alvo/stop.

Uso:
    python scripts/auditoria/filtro_15x.py
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from winbookcore.dominio import a9, parametros as P  # noqa: E402
import backtest_a9 as bt  # noqa: E402

SESSOES = ["2026-11-16", "2026-11-18"]


def episodios(snaps, zonas, campo):
    """Episodios de borda: serie de >=8 snaps a <=campo de uma borda, 20-120s."""
    mids = [m for _, m in snaps]
    ts = [t for t, _ in snaps]
    agrup = {}
    for i, (t, m) in enumerate(zip(ts, mids)):
        for z in zonas:
            lo, hi = min(z), max(z)
            for nome, borda in (("hi", hi), ("lo", lo)):
                if abs(m - borda) <= campo:
                    agrup.setdefault((nome, borda), []).append((i, t))
    eps = []
    for (nome, borda), serie in agrup.items():
        serie.sort()
        bloco = []
        for i, t in serie:
            if bloco and (t - bloco[-1][1]).total_seconds() > 45:
                eps.append((nome, borda, bloco))
                bloco = []
            bloco.append((i, t))
        if bloco:
            eps.append((nome, borda, bloco))
    return mids, ts, [(n, b, bl) for n, b, bl in eps
                      if len(bl) >= 8 and 20 <= (bl[-1][1] - bl[0][1]).total_seconds() <= 120]


def simula(mids, ts, eps, agressao, alvo, stop, custo, fator):
    """Roda os episodios com uma posicao por vez. fator=None desliga o 1.5x."""
    trades = []
    livre = None
    for i in range(1, len(mids)):
        pass  # placeholder para manter assinatura legivel
    for nome, borda, bl in eps:
        i_fim = bl[-1][0]
        t_ini, t_fim = bl[0][1], bl[-1][1]
        if livre is not None and t_fim < livre:
            continue
        comp, vend = agressao(t_ini, t_fim)
        if comp + vend < P.AGRESSAO_MIN:
            continue
        # direcao pelo lado com mais volume
        if comp == vend:
            continue
        dirn = 1 if comp > vend else -1
        # FILTRO EM TESTE
        if fator is not None:
            favor = comp if dirn > 0 else vend
            contra = vend if dirn > 0 else comp
            if contra > 0 and favor < contra * fator:
                continue
        ent = mids[i_fim]
        t_sai = None
        pnl = None
        for k in range(i_fim + 1, len(mids)):
            d = (mids[k] - ent) * dirn
            if d >= alvo:
                pnl, t_sai = alvo, ts[k]
                break
            if d <= -stop:
                pnl, t_sai = -stop, ts[k]
                break
        if pnl is None:
            pnl, t_sai = (mids[-1] - ent) * dirn, ts[-1]
        trades.append(pnl - custo)
        livre = t_sai
    return trades


def main():
    print(f"{'sessao':<12} {'zonas':<7} {'filtro':<8} {'n':>4} {'total':>10} {'mediana':>9} {'acerto':>7}")
    print("-" * 62)
    for dia in SESSOES:
        snaps = bt.carrega_mids(dia)
        ticks = bt.carrega_ticks(dia)
        mids = [m for _, m in snaps]
        ts = [t for t, _ in snaps]

        pern = a9.zigzag(mids, P.FILTRO_ZIG)
        if len(pern) < P.PERNADAS_MIN:
            print(f"{dia}: pernadas insuficientes")
            continue
        alvo = a9.pct(pern, P.ALVO_PCT)
        stop = a9.pct(pern, P.STOP_PCT)

        for modo, zfonte in (("dia", mids), ("curta", mids[-6000:])):
            zonas = bt.zonas_tempo(zfonte, ts[-len(zfonte):])
            _m, _t, eps = episodios(snaps, zonas, P.CAMPO)

            import bisect
            tick_ts = [t.timestamp() for t, _, _ in ticks]
            def agressao(t0, t1):
                lo = bisect.bisect_left(tick_ts, t0.timestamp())
                hi = bisect.bisect_right(tick_ts, t1.timestamp())
                c = v = 0.0
                for _, vol, lado in ticks[lo:hi]:
                    if lado > 0: c += vol
                    elif lado < 0: v += vol
                return c, v

            for fator in (None, 1.5):
                tr = simula(mids, ts, eps, agressao, alvo, stop, P.CUSTO, fator)
                n = len(tr)
                tot = sum(tr)
                med = a9.pct(tr, 50) if tr else 0
                ac = (sum(1 for x in tr if x > 0) / n * 100) if n else 0
                print(f"{dia:<12} {modo:<7} {'1.5x' if fator else 'livre':<8} "
                      f"{n:>4} {tot:>10.1f} {med:>9.1f} {ac:>6.1f}%")


if __name__ == "__main__":
    main()
