from __future__ import annotations

"""Funil da absorção no dia: quantos frames passam cada condição.

Rodar com .venv/bin/python (tem psycopg2).
"""
import datetime
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "core", "python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import compara_gatilhos as cg
import psycopg2

from winbookcore.dominio.mercado import Snapshot, Tick
from winbookcore.dominio.rastreador import RastreadorMicroestrutura
from winbookcore.dominio.microestrutura import (
    AGRESSAO_MIN_ABSORCAO, DESEQUILIBRIO_MIN_ABSORCAO, LIMITE_RUPTURA_PTS,
    TOLERANCIA_ZONA, distancia_zonas,
)

def main(dia, h0="09:30", h1="10:00"):  # noqa: PLR0915
    conn = psycopg2.connect(cg.DSN)
    cur = conn.cursor()
    ticks = cg._le_ticks(cur, dia)
    snaps = cg._le_snapshots(cur, dia)
    t0 = datetime.datetime.fromisoformat(f"{dia}T{h0}").timestamp()
    t1 = datetime.datetime.fromisoformat(f"{dia}T{h1}").timestamp()
    r = RastreadorMicroestrutura()
    r.janela_fluxo_s = 3.0
    lista = list(snaps.items())
    si = 0
    funil = {"frames": 0, "zona": 0, "vol_compra": 0, "desq": 0, "dmid": 0,
             "nivel": 0, "fila": 0, "ok": 0}
    from collections import Counter
    por_que_corta = Counter()
    for ts, _m, bid, ask, last, vol, lado, flags in ticks:
        tm = ts.timestamp()
        if tm < t0 or tm > t1:
            continue
        r.empurra_tick(Tick(ts=ts, symbol="WINZ26", time_msc=_m, bid=bid,
                            ask=ask, last=last, volume=vol, lado=lado or 0,
                            t_recv_ns=0, flags_tick=flags or 0))
        while si < len(lista) and lista[si][0] <= ts:
            sts, ladder = lista[si]
            if bid > 0 and ask > 0:
                r.empurra_snapshot(Snapshot(ts=sts, t_recv_ns=0, bid=bid,
                                            ask=ask, ladder=tuple(ladder)))
            si += 1
        # frame atual
        funil["frames"] += 1
        snap = r._ultimo_snap
        if snap is None or not r._fluxo:
            continue
        d = distancia_zonas(snap.mid, r._zonas())
        if d > TOLERANCIA_ZONA:
            por_que_corta["fora_zona"] += 1
            continue
        funil["zona"] += 1
        vc, vv, vc_ant, vv_ant = r._volumes()
        if vc < AGRESSAO_MIN_ABSORCAO:
            por_que_corta["vol"] += 1
            continue
        funil["vol_compra"] += 1
        soma = vc + vv
        desq = (vc - vv) / soma if soma else 0.0
        if desq < DESEQUILIBRIO_MIN_ABSORCAO:
            por_que_corta["desq"] += 1
            continue
        funil["desq"] += 1
        p_ini, p_fim = r._preco_ini_e_fim(snap)
        dmid = p_fim - p_ini
        if not (-LIMITE_RUPTURA_PTS <= dmid <= 0.0):
            por_que_corta["dmid"] += 1
            continue
        funil["dmid"] += 1
        q_bid, q_ask, p_bid, p_ask = r._topo_livro(snap)
        if p_ask != r._ultimo_p_ask:
            por_que_corta["nivel"] += 1
            continue
        funil["nivel"] += 1
        if not (q_ask >= r._ultimo_q_ask or r._recomposicao_ask(snap, q_ask, p_ask) > 0):
            por_que_corta["fila"] += 1
            continue
        funil["fila"] += 1
        if r._em_cooldown("absorcao", ts.timestamp()):
            por_que_corta["cooldown"] += 1
            continue
        funil["ok"] += 1
    print("funil:", funil)
    print("cortes:", por_que_corta.most_common(12))
    conn.close()

if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "2026-12-08",
         sys.argv[2] if len(sys.argv) > 2 else "09:30",
         sys.argv[3] if len(sys.argv) > 3 else "10:00")
