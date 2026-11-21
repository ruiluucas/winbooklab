"""Calibração empírica de absorção/exaustão contra os dias reais do banco.

POR QUE ESTE SCRIPT EXISTE
    Os detectores de `dominio/microestrutura.py` foram testados com cenários
    sintéticos. Nenhum deles foi confrontado com o WIN de verdade. Sem isso, um
    limiar de `AGRESSAO_MIN_ABSORCAO = 50` é um palpite — pode disparar zero
    vezes (inútil) ou em todo tick (ruído).

    Este script reprocessa os dias completos em ordem cronológica, mesclando
    `tick` e `book`, e mede:
      - quantas vezes cada detector dispara por dia;
      - o deslocamento do preço 5 / 15 / 30 s DEPOIS do disparo.

SEM LOOK-AHEAD
    O processamento é estritamente sequencial: em cada instante só se usa o
    que já chegou. O retorno é medido buscando o preço FUTURO, o que é o
    objetivo da medição — mas ele nunca alimenta o detector.

O QUE ELE NÃO FAZ
    Não escolhe limiar olhando o resultado. Imprime a distribuição e deixa a
    decisão explícita em `--limiar`, para o número ficar registrado no
    comando que gerou a tabela.

USO
    env -u PYTHONPATH python scripts/calibrar_microestrutura.py --dias 16,17,18
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "core", "python"))

from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402
from winbookcore.dominio.mercado import Snapshot, Tick  # noqa: E402
from winbookcore.dominio.rastreador import RastreadorMicroestrutura  # noqa: E402

BRT = timezone(timedelta(hours=-3))
SYM = "WINZ26"
DSN_PADRAO = "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"

#: Horizontes de medição pós-disparo (segundos).
HORIZONTES = (5, 15, 30)


def _dsn() -> str:
    return (os.getenv("WBL_RESEARCH_DSN") or os.getenv("DATABASE_URL")
            or DSN_PADRAO)


def _conecta():
    import psycopg2
    return psycopg2.connect(_dsn())


def _dia_alvo(cur, dia: int):
    """Primeira data com pregão do dia pedido (16 -> 2026-11-16)."""
    cur.execute("""select distinct date(ts) from tick
                   where symbol=%s and extract(day from ts)=%s
                   order by 1""", (SYM, dia))
    r = cur.fetchall()
    return r[0][0] if r else None


def _carrega_dia(cur, data):
    """(eventos, ticks_para_futuro) do dia, ordenados por ts."""
    ini = datetime.combine(data, datetime.min.time(), BRT)
    fim = ini + timedelta(days=1)
    cur.execute("""select ts, bid, ask, last, volume, lado_inferido, time_msc
                   from tick where symbol=%s and ts>=%s and ts<%s
                   and volume>0 order by ts""", (SYM, ini, fim))
    ticks = cur.fetchall()
    cur.execute("""select ts, lado, nivel, preco, volume from book
                   where symbol=%s and ts>=%s and ts<%s
                   order by ts, lado, nivel""", (SYM, ini, fim))
    books = cur.fetchall()

    # Agrupa o book por timestamp: cada `ts` é UM snapshot com 10 níveis.
    snaps = defaultdict(list)
    for ts, lado, _nivel, preco, vol in books:
        snaps[ts].append((lado, preco, vol))

    eventos = []
    for ts, bid, ask, last, vol, lado, msc in ticks:
        eventos.append((ts, "tick", (bid, ask, last, vol, lado, msc)))
    for ts, ladder in snaps.items():
        precos_b = [p for l, p, _ in ladder if int(l) == 2]
        precos_a = [p for l, p, _ in ladder if int(l) == 1]
        if not precos_b or not precos_a:
            continue
        ladder_t = tuple((LADO_BID if int(l) == 2 else LADO_ASK, int(p), int(v))
                         for l, p, v in ladder)
        eventos.append((ts, "book", (max(precos_b), min(precos_a), ladder_t)))
    eventos.sort(key=lambda e: e[0])
    return eventos, ticks


def _preco_futuro(ticks, t_alvo, idx_ini, preco_ref):
    """Primeiro `last` com ts >= t_alvo, a partir de `idx_ini`.

    Devolve (preco, existe). Sem tick depois, devolve `preco_ref` e False —
    não se inventa um preço.
    """
    j = idx_ini
    n = len(ticks)
    while j < n and ticks[j][0] < t_alvo:
        j += 1
    if j >= n:
        return preco_ref, False
    return float(ticks[j][3]), True


def processa_dia(cur, data, bin_pontos=5):
    eventos, ticks = _carrega_dia(cur, data)
    if not eventos:
        return None

    rast = RastreadorMicroestrutura(bin_pontos=bin_pontos)
    disparos = {"absorcao_compra": [], "absorcao_venda": [],
                "exaustao_alta": [], "exaustao_baixa": []}
    idx_tick = 0
    n_tick = n_snap = 0
    ultimo_preco = None

    for ts, tipo, dado in eventos:
        if tipo == "tick":
            bid, ask, last, vol, lado, msc = dado
            t = Tick(ts=ts, symbol=SYM, time_msc=int(msc or 0),
                     bid=float(bid), ask=float(ask), last=float(last),
                     volume=float(vol), lado=int(lado or 0), t_recv_ns=1)
            antes_abs = rast.absorcao_atual
            antes_exa = rast.exaustao_atual
            rast.empurra_tick(t)
            ultimo_preco = float(last)
            n_tick += 1
            # Avança o índice de futuro para o tick atual.
            while idx_tick < len(ticks) and ticks[idx_tick][0] <= ts:
                idx_tick += 1
        else:
            bid, ask, ladder = dado
            snap = Snapshot(ts=ts, t_recv_ns=1, bid=float(bid), ask=float(ask),
                            ladder=ladder)
            antes_abs = rast.absorcao_atual
            antes_exa = rast.exaustao_atual
            rast.empurra_snapshot(snap)
            n_snap += 1

        # Disparou AGORA? (transição de None -> valor)
        novo_abs = rast.absorcao_atual
        novo_exa = rast.exaustao_atual
        if novo_abs and novo_abs != antes_abs:
            chave = f"absorcao_{novo_abs}"
            disparos[chave].append(_mede(ticks, idx_tick, ts, ultimo_preco))
        if novo_exa and novo_exa != antes_exa:
            chave = f"exaustao_{novo_exa}"
            disparos[chave].append(_mede(ticks, idx_tick, ts, ultimo_preco))

    resumo = rast.sessao.resumo()
    return {
        "data": str(data), "n_tick": n_tick, "n_snap": n_snap,
        "poc": resumo.poc, "vah": resumo.vah, "val": resumo.val,
        "vol_total": resumo.vol_total, "n_bins": resumo.n_bins,
        "disparos": {k: v for k, v in disparos.items()},
    }


def _mede(ticks, idx, ts, preco_ref):
    """Deslocamento do preço em cada horizonte após o disparo."""
    out = {"t": ts.isoformat(), "preco": preco_ref}
    for h in HORIZONTES:
        p, existe = _preco_futuro(ticks, ts + timedelta(seconds=h), idx, preco_ref)
        out[f"d{h}"] = (p - preco_ref) if existe else None
    return out


def _stats(vals):
    v = [x for x in vals if x is not None]
    if not v:
        return None
    v.sort()
    n = len(v)
    med = v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2
    return {"n": n, "med": round(med, 1), "max": round(v[-1], 1),
            "min": round(v[0], 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="16,17,18")
    ap.add_argument("--bin", type=int, default=5)
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    cur = _conecta().cursor()
    saida = []
    for d in [int(x) for x in a.dias.split(",")]:
        data = _dia_alvo(cur, d)
        if data is None:
            print(f"dia {d}: sem dado")
            continue
        print(f"\n{'='*66}\n{data}  (processando…)", flush=True)
        r = processa_dia(cur, data, a.bin)
        if r is None:
            continue
        saida.append(r)
        print(f"  ticks: {r['n_tick']:>7}   snapshots: {r['n_snap']:>7}   "
              f"bins: {r['n_bins']:>4}   vol: {r['vol_total']:>10.0f}")
        print(f"  POC {r['poc']}  VAH {r['vah']}  VAL {r['val']}")
        for k in ("absorcao_compra", "absorcao_venda",
                  "exaustao_alta", "exaustao_baixa"):
            ev = r["disparos"][k]
            print(f"  {k:<16} {len(ev):>4} disparos", end="")
            for h in HORIZONTES:
                s = _stats([e[f"d{h}"] for e in ev])
                print(f"  | {h}s {s['med']:>+6.1f}" if s else f"  | {h}s    --", end="")
            print()

    if saida:
        print(f"\n{'='*66}\nTOTAL")
        for k in ("absorcao_compra", "absorcao_venda",
                  "exaustao_alta", "exaustao_baixa"):
            todos = [e for r in saida for e in r["disparos"][k]]
            print(f"  {k:<16} {len(todos):>4}", end="")
            for h in HORIZONTES:
                s = _stats([e[f"d{h}"] for e in todos])
                print(f"  | {h}s {s['med']:>+6.1f}" if s else f"  | {h}s    --", end="")
            print()

    if a.json:
        json.dump(saida, open(a.json, "w"), default=str, indent=1)
        print(f"\nJSON: {a.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
