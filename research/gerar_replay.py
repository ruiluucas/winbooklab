"""Gera um dia de REPLAY para o app a partir do banco (08/12/2026).

O QUE O APP ESPERA (medido em `app/data/replay/20261126/`, não suposto)

    indice.json
      dia, symbol, gerado, origem
      refDia   : {poc, hvn[], lvn[]}      -- perfil do dia (Volume Profile)
      perfilDev: [{ts, poc, hvn[], lvn[]}] -- perfil a cada ~2 min
      blocos   : [{arquivo, inicio, fim, label, colunas, celulas,
                   precoMin, precoMax, kb}]
      trades   : []                        -- eventos marcados

    bloco_XX.json  -> uma LISTA de colunas (uma por segundo):
      {ts, mid, celulas: [[lado, preco, volume], ...], compra, venda}
        lado 1 = ask, 2 = bid (convenção MT5, ver dominio/lado.py)

O QUE ESTE GERADOR ADICIONA
    Os `trades` são os eventos de absorção e exaustão de
    `research/conta_absorcao_exaustao.py`, marcados para ver no gráfico.

    ATENÇÃO: o controle (`controle_absorcao.py`) mostrou que absorção dispara
    MAIS em horários sorteados que no dado real (433 vs 157), e exaustão é
    indistinguível (percentil 85%). Os marcadores são VISUALIZAÇÃO do
    detector, não sinal aprovado.

ESTRUTURA (07/12/2026)
    Cada etapa é uma função — `_snapshots`, `_eventos`, `_colunas`,
    `_perfil_dev`, `_blocos` — para a `principal()` caber em
    `max-statements = 60` do `pyproject.toml`. Arquivo novo nasce abaixo do
    limite; não entra na lista de dívida do Ruff.

USO
    DSN='...' python research/gerar_replay.py
"""
from __future__ import annotations

import bisect
import datetime
import json
import os
import sys
from collections import defaultdict, deque

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import conta_absorcao_exaustao as contador  # noqa: E402
from winbookcore.dominio import microestrutura as micro  # noqa: E402
from winbookcore.dominio.lado import Lado  # noqa: E402
from winbookcore.dominio.mercado import Snapshot  # noqa: E402

DIA = "20261208"
DIA_ISO = "2026-12-08"
INI = f"{DIA_ISO} 09:30:00-03"
FIM = f"{DIA_ISO} 16:00:00-03"
BLOCO_MIN = 30
SAIDA = os.path.join(RAIZ, "app", "data", "replay", DIA)
TZ = datetime.timezone(datetime.timedelta(hours=-3))


def _volume_profile(pares: list[tuple[float, float]]):
    """POC, HVN e LVN do perfil por preço.

    `pares` = (preço, volume). POC é o nível de maior volume; HVN acima de 70%
    do pico; LVN abaixo de 30%. Os cortes ficam num lugar só, para o perfil do
    dia e o de desenvolvimento usarem a mesma régua.
    """
    if not pares:
        return 0.0, [], []
    por_preco: dict[float, float] = defaultdict(float)
    for preco, vol in pares:
        por_preco[round(preco, 0)] += vol
    if not por_preco:
        return 0.0, [], []
    pico = max(por_preco.values())
    if pico <= 0:
        return 0.0, [], []
    poc = max(por_preco, key=lambda k: por_preco[k])
    precos = sorted(por_preco)
    hvn = [p for p in precos if por_preco[p] >= 0.7 * pico]
    lvn = [p for p in precos if por_preco[p] <= 0.3 * pico]
    return float(poc), hvn, lvn


def _snapshots(brutos) -> list[Snapshot]:
    """Agrupa as linhas de `book` em `Snapshot` com ladder ordenado."""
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
    return snaps


def _eventos(ticks, snaps, zonas) -> list[dict]:
    """Absorção e exaustão no formato `trades` do replay."""
    snap_ts = [s.ts.timestamp() for s in snaps]
    ofi_hist: deque = deque()

    def ofi_em(t: float) -> float:
        while ofi_hist and t - ofi_hist[0][0] > contador.OFFI_S:
            ofi_hist.popleft()
        return sum(x[1] for x in ofi_hist)

    jan: deque = deque()
    ultima_abs = ultima_exa = 0.0
    agressao_antes = 0.0
    i_snap = 0
    snap_antes: Snapshot | None = None
    eventos: list[dict] = []
    ordem = 0

    def _registra(ts, p_fim, d, tipo, direcao):
        nonlocal ordem
        ordem += 1
        return {
            "sessao_id": DIA_ISO, "ordem_na_sessao": ordem,
            "ts_entrada": ts.isoformat(),
            "entrada": p_fim, "saida": p_fim, "direcao": direcao,
            "resultado": "-", "motivo": tipo,
            "risco_pts": round(d, 1), "mfe": 0.0, "mae": 0.0,
            "pontos_liquidos": 0.0, "reancorado": False,
            "origem": tipo.replace(":", "_"),
        }

    for ts, last, vol, vc, vv in ticks:
        agora = ts.timestamp()
        while i_snap < len(snaps) and snap_ts[i_snap] <= agora:
            atual = snaps[i_snap]
            ofi_hist.append((snap_ts[i_snap], micro.ofi(snap_antes, atual)))
            snap_antes = atual
            i_snap += 1

        jan.append((agora, float(last), float(vc), float(vv)))
        while jan and agora - jan[0][0] > contador.JANELA_S:
            jan.popleft()
        if agora - jan[0][0] < contador.JANELA_S - 0.01:
            continue
        if agora - ultima_abs < contador.JANELA_S and agora - ultima_exa < contador.JANELA_S:
            continue

        v_compra = sum(x[2] for x in jan)
        v_venda = sum(x[3] for x in jan)
        p_ini, p_fim = jan[0][1], jan[-1][1]
        atual = snaps[min(i_snap, len(snaps) - 1)]
        j = bisect.bisect_right(snap_ts, agora - contador.JANELA_S) - 1
        antes = snaps[max(j, 0)]
        _, qb, _, qa = micro._topo(atual)
        _, qb0, _, qa0 = micro._topo(antes)
        leitura = micro.LeituraFluxo(
            vol_compra=v_compra, vol_venda=v_venda,
            preco_ini=p_ini, preco_fim=p_fim,
            q_bid=qb, q_bid_antes=qb0, q_ask=qa, q_ask_antes=qa0,
            ofi_1s=ofi_em(agora))
        d = contador._dist_zona(p_fim, zonas)

        a = micro.absorcao(leitura, d)
        if a and agora - ultima_abs >= contador.JANELA_S:
            eventos.append(_registra(ts, p_fim, d, f"absorcao:{a}",
                                     1 if a == "compra" else -1))
            ultima_abs = agora

        e = micro.exaustao(leitura, d, agressao_antes)
        if e and agora - ultima_exa >= contador.JANELA_S:
            eventos.append(_registra(ts, p_fim, d, f"exaustao:{e}",
                                     -1 if e == "alta" else 1))
            ultima_exa = agora

        agressao_antes = v_compra + v_venda
    return eventos


def _colunas(ticks, snaps) -> list[dict]:
    """Uma coluna por segundo: mid, book do topo e agressão da fita.

    Aceita duas formas de `ticks`:
        (ts, last, volume, compra, venda)   <- consulta com lado_inferido
        (ts, last, volume, lado)            <- consulta só com o lado

    As duas aparecem em scripts diferentes deste diretório; normalizar aqui
    evita que cada chamador repita a conversão (e é o bug que apareceu em
    08/12/2026: `ValueError: expected 5, got 4`).
    """
    colunas: dict[int, dict] = {}

    def _celula(seg: int) -> dict:
        return colunas.setdefault(seg, {"ts": float(seg), "mid": None,
                                        "celulas": [], "compra": 0.0, "venda": 0.0})

    for linha in ticks:
        ts, last, vol = linha[0], linha[1], linha[2]
        if len(linha) >= 5:
            vc, vv = float(linha[3]), float(linha[4])
        else:
            lado = linha[3] if len(linha) > 3 else 0
            vc = float(vol) if lado == 1 else 0.0
            vv = float(vol) if lado == -1 else 0.0
        c = _celula(int(ts.timestamp()))
        if c["mid"] is None:
            c["mid"] = float(last)
        c["compra"] += vc
        c["venda"] += vv

    ultimo: dict[int, Snapshot] = {}
    for s in snaps:
        ultimo[int(s.ts.timestamp())] = s
    for seg, s in ultimo.items():
        c = _celula(seg)
        c["mid"] = (s.bid + s.ask) / 2.0
        c["celulas"] = [[int(lado.value), float(preco), float(v)]
                        for lado, preco, v in s.ladder]
    return [colunas[k] for k in sorted(colunas)]


def _perfil_dev(ticks) -> list[dict]:
    """Perfil acumulado a cada ~2 min."""
    if not ticks:
        return []
    proximo = ticks[0][0].timestamp() + 120
    acum: list[tuple[float, float]] = []
    saida: list[dict] = []
    for ts, last, vol, *_ in ticks:
        acum.append((float(last), float(vol)))
        if ts.timestamp() >= proximo:
            p, h, l = _volume_profile(acum)
            saida.append({"ts": int(ts.timestamp()), "poc": p,
                          "hvn": h[-20:], "lvn": l[-20:]})
            proximo += 120
    return saida


def _blocos(ordenadas: list[dict], destino: str) -> list[dict]:
    """Fatia as colunas em blocos de BLOCO_MIN e grava cada um."""
    os.makedirs(destino, exist_ok=True)
    for velho in os.listdir(destino):
        if velho.endswith(".json"):
            os.remove(os.path.join(destino, velho))

    blocos: list[dict] = []
    tam = BLOCO_MIN * 60
    ini_ep = int(datetime.datetime.fromisoformat(INI).timestamp())
    fim_ep = int(datetime.datetime.fromisoformat(FIM).timestamp())
    idx = 0
    while ini_ep < fim_ep:
        a, b = ini_ep, min(ini_ep + tam, fim_ep)
        fatia = [c for c in ordenadas if a <= c["ts"] < b]
        if fatia:
            precos = [p for c in fatia for _, p, _ in c["celulas"]]
            nome = f"bloco_{idx:02d}.json"
            bruto = json.dumps(fatia, separators=(",", ":"))
            with open(os.path.join(destino, nome), "w", encoding="utf-8") as f:
                f.write(bruto)
            ia = datetime.datetime.fromtimestamp(a, TZ)
            ib = datetime.datetime.fromtimestamp(b, TZ)
            blocos.append({
                "arquivo": nome,
                "inicio": ia.strftime("%Y-%m-%dT%H:%M:%S"),
                "fim": ib.strftime("%Y-%m-%dT%H:%M:%S"),
                "label": f"{ia:%H:%M}–{ib:%H:%M}",
                "colunas": len(fatia),
                "celulas": sum(len(c["celulas"]) for c in fatia),
                "precoMin": min(precos) if precos else 0.0,
                "precoMax": max(precos) if precos else 0.0,
                "kb": round(len(bruto) / 1024),
            })
            idx += 1
        ini_ep = b
    return blocos


def principal() -> int:
    print("lendo do banco...", flush=True)
    with contador._conecta() as con, con.cursor() as cur:
        cur.execute("""
            SELECT ts, last, volume,
                   CASE WHEN lado_inferido = 1 THEN volume ELSE 0 END,
                   CASE WHEN lado_inferido = -1 THEN volume ELSE 0 END
            FROM tick WHERE ts >= %s AND ts <= %s AND last > 0 AND volume > 0
            ORDER BY ts
        """, (INI, FIM))
        ticks = cur.fetchall()
        cur.execute("""
            SELECT t_recv_ns, ts, lado, nivel, preco, volume
            FROM book WHERE ts >= %s AND ts <= %s
            ORDER BY t_recv_ns, lado DESC, nivel ASC
        """, (INI, FIM))
        brutos = cur.fetchall()
    print(f"  {len(ticks):,} ticks, {len(brutos):,} níveis", flush=True)

    snaps = _snapshots(brutos)
    zonas = contador._zonas([(s.bid + s.ask) / 2.0 for s in snaps])
    print(f"  {len(snaps):,} snapshots, {len(zonas)} zonas", flush=True)

    print("detectando eventos...", flush=True)
    eventos = _eventos(ticks, snaps, zonas)

    print("montando colunas...", flush=True)
    ordenadas = _colunas(ticks, snaps)

    poc, hvn, lvn = _volume_profile([(float(l), float(v)) for _, l, v, _, _ in ticks])
    print(f"  {len(ordenadas):,} colunas | POC={poc:.0f} HVN={len(hvn)} LVN={len(lvn)}",
          flush=True)

    blocos = _blocos(ordenadas, SAIDA)
    indice = {
        "dia": DIA_ISO, "symbol": "WINZ26",
        "gerado": datetime.datetime.now(TZ).isoformat(timespec="seconds"),
        "refDia": {"poc": poc, "hvn": hvn, "lvn": lvn},
        "perfilDev": _perfil_dev(ticks),
        "blocos": blocos,
        "trades": eventos,
        "origem": ("banco mercado 08/12 09:30-16:00 via research/gerar_replay.py"
                   " — absorcao/exaustao marcadas, NAO aprovadas (controle "
                   "indistinguivel do acaso)"),
    }
    with open(os.path.join(SAIDA, "indice.json"), "w", encoding="utf-8") as f:
        json.dump(indice, f, separators=(",", ":"))

    n_abs = sum(1 for e in eventos if "absorcao" in e["origem"])
    print()
    print("=" * 60)
    print(f"REPLAY GERADO: {SAIDA}")
    print(f"  {len(blocos)} blocos, {sum(b['colunas'] for b in blocos):,} colunas, "
          f"{sum(b['kb'] for b in blocos):,} KB")
    print(f"  {len(eventos)} eventos ({n_abs} abs, {len(eventos) - n_abs} exa)")
    print(f"  POC {poc:.0f} | HVN {len(hvn)} | LVN {len(lvn)}")
    print("=" * 60)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
