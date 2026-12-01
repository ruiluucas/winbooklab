"""Instrumenta o Rastreador REAL com a série do dia e conta o funil dele.

POR QUE NÃO USAR MEU MODELO
    Tentei duas vezes reimplementar a janela de agressão em script e as duas
    deram zero disparos, enquanto o teste sintético do rastreador dá 0,5033.
    A diferença é que o rastreador mantém `_vol_janela` em O(1) e captura a
    base dentro de `_expira_fluxo`, com a ordem exata das operações.

    Em vez de continuar imitando, este script USA o rastreador: alimenta
    `empurra_tick` e `empurra_snapshot` com os dados do dia e lê
    `exaustao_atual` depois de cada snapshot. Se der zero, é o rastreador.

Uso:
    python research/rastreador_na_serie.py
"""
from __future__ import annotations

import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent / "core" / "python"))
sys.path.insert(0, str(RAIZ))

from winbookcore.dominio.mercado import Snapshot, Tick  # noqa: E402
from winbookcore.dominio.rastreador import RastreadorMicroestrutura  # noqa: E402

from exaustao_serie_nova import _book_no_ms, carrega  # noqa: E402


def main() -> int:
    dia = sys.argv[1] if len(sys.argv) > 1 else "2026-12-01"
    ticks, book = carrega(dia)
    print(f"{dia}: {len(ticks)} ticks, {len(book)} snapshots de book")

    r = RastreadorMicroestrutura(janela_fluxo_s=30.0)
    conta = Counter()
    eventos = []
    ultimo_ms = -1

    for i, t in enumerate(ticks):
        ts = t["t"]
        r.empurra_tick(Tick(
            ts=datetime.fromtimestamp(ts, tz=timezone.utc), symbol="WINZ26",
            time_msc=int(ts * 1000), bid=t["bid"], ask=t["ask"],
            last=t["last"], volume=t["vol"], lado=t["lado"],
            t_recv_ns=int(ts * 1e9), t_ponte_ns=0, t_commit_ns=0,
            rtt_ponte_ns=0, flags_tick=0))

        ms = int(ts * 1000)
        if ms == ultimo_ms:
            continue
        ultimo_ms = ms
        j = _book_no_ms(book, ms)
        if not j:
            conta["sem_snapshot"] += 1
            continue
        # ladder do domínio é `(Lado, preco_int, volume_int)` — 3 campos, sem
        # o nível. Passar 4 levanta "too many values to unpack" em `_topo`.
        ladder = tuple((int(l), int(p), int(round(v)))
                       for l, _n, p, v in j)
        mid = (t["bid"] + t["ask"]) / 2.0
        snap = Snapshot(
            ts=datetime.fromtimestamp(ts, tz=timezone.utc),
            t_recv_ns=int(ts * 1e9), bid=t["bid"], ask=t["ask"],
            ladder=ladder)
        r.empurra_snapshot(snap)
        conta["snapshots"] += 1
        if r.exaustao_atual:
            conta["DISPAROU_" + r.exaustao_atual] += 1
            eventos.append((ts, r.exaustao_atual, mid))

    print()
    print("CONTADORES DO RASTREADOR REAL:")
    for k in ("sem_snapshot", "snapshots", "DISPAROU_alta", "DISPAROU_baixa"):
        print(f"  {k:20} {conta.get(k, 0):8d}")

    if eventos:
        # uma posicao por vez
        aceitos = []
        livre = -1e9
        for ts, s, mid in eventos:
            if ts < livre:
                continue
            aceitos.append((ts, s, mid))
            livre = ts + 240
        print(f"\neventos brutos: {len(eventos)} | "
              f"apos uma-posicao-por-vez: {len(aceitos)}")
        for ts, s, mid in aceitos[:8]:
            hora = datetime.fromtimestamp(ts).strftime("%H:%M:%S")
            print(f"  {hora}  {s:6}  mid={mid:.0f}")
    else:
        print("\nNENHUM disparo. O rastreador real, com o dado real, nao "
              "aciona a exaustao neste dia.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
