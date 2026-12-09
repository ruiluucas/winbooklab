"""Conta absorção e exaustão no dado real de 08/12 (09:30–16:00).

O QUE ESTE SCRIPT FAZ — E O QUE ELE NÃO FAZ
    Conta OCORRÊNCIAS com os detectores de `dominio/microestrutura.py`,
    calibrados em dado real em 21/11. Não inventa limiar.

    NÃO afirma EV, direção, nem que o evento "funciona". Um dia não sustenta
    conclusão — a regra herdada do projeto exige 5+ sessões com controle
    pareado por horário. Aqui só se mede FREQUÊNCIA e onde acontece.

SCHEMA (medido, não suposto — três erros custaram tempo)
    1. `tick.lado_inferido`: 1 = compra, -1 = venda, 0 = indefinido.
    2. `book` é LONGO: uma linha por nível. `LADO_BID = 2`, `LADO_ASK = 1`
       (convenção MT5, ver `dominio/lado.py`).
    3. **`nivel` NÃO é 0 para os dois lados**: o bid ocupa 0–9 e o ask 10–19.
       Filtrar `nivel = 0` devolve `ask = NULL` e o script relata 0 eventos
       sem levantar erro. O topo do ask é `nivel = 10`.

O OFI
    `exaustao()` exige `ofi_1s != 0`. Preencher com 0 por omissão faz o
    detector devolver None SEMPRE — foi o que aconteceu na primeira execução:
    155 absorções e 0 exaustões. Aqui o OFI é calculado de verdade com
    `micro.ofi(anterior, atual)`, acumulado na janela de 1 s.

USO
    DSN='host=127.0.0.1 port=5435 dbname=mercado user=postgres password=...' \
      python research/conta_absorcao_exaustao.py
"""
from __future__ import annotations

import bisect
import datetime
import os
import sys
from collections import defaultdict, deque

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))

from winbookcore.dominio import microestrutura as micro  # noqa: E402
from winbookcore.dominio.lado import Lado  # noqa: E402
from winbookcore.dominio.mercado import Snapshot  # noqa: E402

JANELA_S = 3.0          # janela curta do domínio (calibrada 21/11)
OFFI_S = 1.0            # janela do OFI (JANELAS_OFI do domínio)
PERNADA_MIN_PTS = 50.0  # FILTRO_ZIG do A9
INI = "2026-12-08 09:30:00-03"
FIM = "2026-12-08 16:00:00-03"


def _conecta():
    import psycopg
    dsn = os.environ.get("DSN")
    if not dsn:
        raise SystemExit("DSN não definido no ambiente")
    return psycopg.connect(dsn)


def _zonas(mids: list[float]) -> list[float]:
    """Extremos de pernadas >= PERNADA_MIN_PTS — a vassoura do A9."""
    if not mids:
        return []
    extremos: list[float] = []
    dirn = 0
    topo = fundo = mids[0]
    for m in mids[1:]:
        if dirn >= 0:
            if m > topo:
                topo = m
            if topo - m >= PERNADA_MIN_PTS:
                extremos.append(topo)
                dirn, fundo = -1, m
                continue
        if dirn <= 0:
            if m < fundo:
                fundo = m
            if m - fundo >= PERNADA_MIN_PTS:
                extremos.append(fundo)
                dirn, topo = 1, m
                fundo = m
    return extremos


def _dist_zona(preco: float, zonas: list[float]) -> float:
    if not zonas:
        return 1e9
    i = bisect.bisect_left(zonas, preco)
    cand = []
    if i < len(zonas):
        cand.append(abs(zonas[i] - preco))
    if i > 0:
        cand.append(abs(zonas[i - 1] - preco))
    return min(cand)


def _le_banco():
    """Ticks com lado inferido e o book completo do pregão."""
    with _conecta() as con, con.cursor() as cur:
        print("lendo ticks...", flush=True)
        cur.execute("""
            SELECT ts, last, volume,
                   CASE WHEN lado_inferido = 1 THEN volume ELSE 0 END,
                   CASE WHEN lado_inferido = -1 THEN volume ELSE 0 END
            FROM tick
            WHERE ts >= %s AND ts <= %s AND last > 0 AND volume > 0
            ORDER BY ts
        """, (INI, FIM))
        ticks = cur.fetchall()
        print(f"  {len(ticks):,} ticks", flush=True)
        print("lendo book (todos os níveis)...", flush=True)
        cur.execute("""
            SELECT t_recv_ns, ts, lado, nivel, preco, volume
            FROM book WHERE ts >= %s AND ts <= %s
            ORDER BY t_recv_ns, lado DESC, nivel ASC
        """, (INI, FIM))
        brutos = cur.fetchall()
        print(f"  {len(brutos):,} níveis", flush=True)
    return ticks, brutos


def _monta_snaps(brutos) -> list[Snapshot]:
    """Um Snapshot por t_recv_ns, com o ladder ordenado (bid->ask, topo 1º)."""
    por_snap: dict[int, list] = defaultdict(list)
    ts_snap: dict[int, datetime.datetime] = {}
    for t_recv, ts, lado, nivel, preco, vol in brutos:
        por_snap[t_recv].append((Lado(lado), int(preco), int(vol)))
        ts_snap[t_recv] = ts

    snaps: list[Snapshot] = []
    for t_recv in sorted(por_snap):
        ladder = tuple(por_snap[t_recv])
        bid = ask = 0.0
        for lado, preco, vol in ladder:
            if lado == Lado.BID and not bid:
                bid = float(preco)
            elif lado == Lado.ASK and not ask:
                ask = float(preco)
        if bid and ask:
            snaps.append(Snapshot(ts=ts_snap[t_recv], t_recv_ns=t_recv,
                                  bid=bid, ask=ask, ladder=ladder))
    print(f"  {len(snaps):,} snapshots utilizáveis", flush=True)
    return snaps


def _conta_eventos(ticks, snaps, zonas) -> dict:
    """Conta absorção/exaustão por lado, por hora, e guarda exemplos."""
    snap_ts = [s.ts.timestamp() for s in snaps]
    ofi_hist: deque = deque()

    def ofi_em(t: float) -> float:
        while ofi_hist and t - ofi_hist[0][0] > OFFI_S:
            ofi_hist.popleft()
        return sum(x[1] for x in ofi_hist)

    st = {
        "jan": deque(),
        "abs": {"compra": 0, "venda": 0},
        "exa": {"alta": 0, "baixa": 0},
        "ultima_abs": 0.0, "ultima_exa": 0.0,
        "agressao_antes": 0.0,
        "exemplos": [],
        "por_hora": {},
        "i_snap": 0,
        "snap_antes": None,
    }

    for ts, last, vol, vc, vv in ticks:
        agora = ts.timestamp()
        while st["i_snap"] < len(snaps) and snap_ts[st["i_snap"]] <= agora:
            atual = snaps[st["i_snap"]]
            ofi_hist.append((snap_ts[st["i_snap"]],
                             micro.ofi(st["snap_antes"], atual)))
            st["snap_antes"] = atual
            st["i_snap"] += 1

        jan = st["jan"]
        jan.append((agora, float(last), float(vc), float(vv)))
        while jan and agora - jan[0][0] > JANELA_S:
            jan.popleft()
        if agora - jan[0][0] < JANELA_S - 0.01:
            continue
        if agora - st["ultima_abs"] < JANELA_S and agora - st["ultima_exa"] < JANELA_S:
            continue

        v_compra = sum(x[2] for x in jan)
        v_venda = sum(x[3] for x in jan)
        p_ini, p_fim = jan[0][1], jan[-1][1]
        atual = snaps[min(st["i_snap"], len(snaps) - 1)]
        j = bisect.bisect_right(snap_ts, agora - JANELA_S) - 1
        antes = snaps[max(j, 0)]
        _, qb, _, qa = micro._topo(atual)
        _, qb0, _, qa0 = micro._topo(antes)
        leitura = micro.LeituraFluxo(
            vol_compra=v_compra, vol_venda=v_venda,
            preco_ini=p_ini, preco_fim=p_fim,
            q_bid=qb, q_bid_antes=qb0, q_ask=qa, q_ask_antes=qa0,
            ofi_1s=ofi_em(agora))
        d = _dist_zona(p_fim, zonas)
        hh = ts.strftime("%H")
        _registra_abs(st, ts, p_fim, d, hh, leitura, v_compra, v_venda,
                      p_ini, agora)
        _registra_exa(st, ts, p_fim, d, hh, leitura, v_compra, v_venda, agora)
        st["agressao_antes"] = v_compra + v_venda
    return st


def _registra_abs(st, ts, p_fim, d, hh, leitura, v_compra, v_venda, p_ini,
                  agora) -> None:
    a = micro.absorcao(leitura, d)
    if not a or agora - st["ultima_abs"] < JANELA_S:
        return
    st["abs"][a] += 1
    hora = st["por_hora"].setdefault(hh, {})
    hora[f"abs_{a}"] = hora.get(f"abs_{a}", 0) + 1
    if len(st["exemplos"]) < 6:
        st["exemplos"].append(
            f"  ABS {a:6s} {ts:%H:%M:%S} px={p_fim:.0f} zc={d:.0f} "
            f"vc={v_compra:.0f} vv={v_venda:.0f} dp={p_fim - p_ini:+.0f}")
    st["ultima_abs"] = agora


def _registra_exa(st, ts, p_fim, d, hh, leitura, v_compra, v_venda,
                  agora) -> None:
    e = micro.exaustao(leitura, d, st["agressao_antes"])
    if not e or agora - st["ultima_exa"] < JANELA_S:
        return
    st["exa"][e] += 1
    hora = st["por_hora"].setdefault(hh, {})
    hora[f"exa_{e}"] = hora.get(f"exa_{e}", 0) + 1
    if len(st["exemplos"]) < 12:
        st["exemplos"].append(
            f"  EXA {e:6s} {ts:%H:%M:%S} px={p_fim:.0f} zc={d:.0f} "
            f"ag_antes={st['agressao_antes']:.0f} agora={v_compra + v_venda:.0f} "
            f"ofi={leitura.ofi_1s:+.0f}")
    st["ultima_exa"] = agora


def _relatorio(ticks, st) -> None:
    dur_min = (ticks[-1][0].timestamp() - ticks[0][0].timestamp()) / 60.0
    t_abs = sum(st["abs"].values())
    t_exa = sum(st["exa"].values())
    print()
    print("=" * 66)
    print(f"SESSÃO {ticks[0][0]:%d/%m %H:%M} -> {ticks[-1][0]:%H:%M}  "
          f"({dur_min:.0f} min, {len(ticks):,} ticks)")
    print("=" * 66)
    print(f"ABSORÇÃO   compra={st['abs']['compra']:6d}  "
          f"venda={st['abs']['venda']:6d}   total={t_abs:6d}   "
          f"({t_abs / dur_min:.2f}/min)")
    print(f"EXAUSTÃO   alta  ={st['exa']['alta']:6d}  "
          f"baixa={st['exa']['baixa']:6d}   total={t_exa:6d}   "
          f"({t_exa / dur_min:.2f}/min)")
    print()
    print("POR HORA")
    for h in sorted(st["por_hora"]):
        itens = "  ".join(f"{k}={v}" for k, v in sorted(st["por_hora"][h].items()))
        print(f"  {h}h  {itens}")
    print()
    print("EXEMPLOS")
    for e in st["exemplos"]:
        print(e)
    print()
    print("LEMBRETE: isto é FREQUÊNCIA, não EV. Um dia não sustenta conclusão.")


def principal() -> int:
    ticks, brutos = _le_banco()
    snaps = _monta_snaps(brutos)
    mid = [(s.bid + s.ask) / 2.0 for s in snaps]
    zonas = _zonas(mid)
    print(f"zonas estruturais (pernadas >= {PERNADA_MIN_PTS:.0f} pts): {len(zonas)}",
          flush=True)
    st = _conta_eventos(ticks, snaps, zonas)
    _relatorio(ticks, st)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
