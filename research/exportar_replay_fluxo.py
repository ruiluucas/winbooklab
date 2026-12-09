"""Exporta replay do app com os trades da Fluxo Estrutural marcados.

MEDIÇÃO (09/12/2026)

    Reproduz a MESMA sequência de `gerar_replay.principal()` chamando as
    funções reais do módulo (`_snapshots(brutos)`, `_colunas(ticks, snaps)`,
    `_blocos(ordenadas, SAIDA)`, `_perfil_dev(ticks)`) — não reescreve o
    formato do app, que depende de `indice.json` + `bloco_XX.json` com
    colunas por segundo.

    Tentativa anterior: assumi `gerar_replay._principal_corpo(cur, ...)`.
    Não existe — `principal()` é monolítica com `DIA`/`INI`/`FIM` globais.
    Assumir a assinatura em vez de ler custou uma rodada.

    Os `trades` do `indice.json` recebem DUAS séries:
        origem "fluxo_estrutural"  os trades reais da estrategia
        origem "aleatorio"         o controle pareado, para comparacao visual

    O controle entra no replay de proposito: ver as entradas aleatorias ao
    lado das da estrategia e o teste mais direto de "isto e edge ou e o dia".

USO
    DSN='...' python research/exportar_replay_fluxo.py --data 2026-12-08
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import fluxo_estrutural as FE  # noqa: E402
import gerar_replay as G  # noqa: E402
import motor_v2_microestrutura as M  # noqa: E402


def _consulta(cur, ini, fim):
    """As mesmas duas queries de `gerar_replay.principal()`."""
    cur.execute("""
        SELECT ts, last, volume,
               CASE WHEN lado_inferido = 1 THEN volume ELSE 0 END,
               CASE WHEN lado_inferido = -1 THEN volume ELSE 0 END
        FROM tick WHERE ts >= %s AND ts <= %s AND last > 0 AND volume > 0
        ORDER BY ts
    """, (ini, fim))
    ticks = cur.fetchall()
    cur.execute("""
        SELECT t_recv_ns, ts, lado, nivel, preco, volume
        FROM book WHERE ts >= %s AND ts <= %s
        ORDER BY t_recv_ns, lado DESC, nivel ASC
    """, (ini, fim))
    brutos = cur.fetchall()
    return ticks, brutos


def trade_para_replay(t: dict, ordem: int) -> dict:
    """Converte um trade da estrategia no formato `trades` do indice.json."""
    d = t["direcao"]
    return {
        "sessao_id": t["ts_sinal"].strftime("%Y-%m-%d"),
        "ordem_na_sessao": ordem,
        "ts_entrada": t["ts_sinal"].isoformat(),
        "ts_fill": t["ts_fill"].isoformat(),
        "entrada": float(t["preco_fill"]),
        "saida": float(t["preco_fill"] + t["bruto"] * d),
        "direcao": "compra" if d > 0 else "venda",
        "resultado": "gain" if t["bruto"] > 0 else "loss",
        "motivo": t["motivo"],
        "risco_pts": round(float(t["alvo"]), 1),
        "mfe": round(float(t["mfe"]), 1),
        "mae": round(float(t["mae"]), 1),
        "pontos_liquidos": round(float(t["bruto"]) - FE.C_PASSIVO, 2),
        "nivel": round(float(t["nivel"]), 1) if t["nivel"] is not None else None,
        "estado_book": int(t["estado"]),
        "reancorado": False,
        "origem": "fluxo_estrutural",
    }


def controle_para_replay(s, p, gaps, limite=40) -> list[dict]:
    """Entradas aleatorias, mesma geometria, para ver no grafico."""
    rng = np.random.default_rng(20261209)
    idx = list(range(10, len(s) - 2))
    out = []
    for k in range(limite):
        d = 1 if k % 2 == 0 else -1
        i = int(rng.choice(idx))
        r = FE.saida(s, i, d, p.stop_pts, 60.0, 900, gaps)
        if r is None:
            continue
        ts = s.index[i]
        out.append({
            "sessao_id": ts.strftime("%Y-%m-%d"),
            "ordem_na_sessao": 1000 + k,
            "ts_entrada": ts.isoformat(),
            "entrada": float(s["mid"].iloc[i]),
            "saida": float(s["mid"].iloc[r["i_sai"]]),
            "direcao": "compra" if d > 0 else "venda",
            "resultado": "gain" if r["bruto"] > 0 else "loss",
            "motivo": r["motivo"],
            "risco_pts": 60.0,
            "mfe": round(float(r["mfe"]), 1),
            "mae": round(float(r["mae"]), 1),
            "pontos_liquidos": round(float(r["bruto"]) - FE.C_PASSIVO, 2),
            "nivel": None,
            "estado_book": None,
            "reancorado": False,
            "origem": "aleatorio",
        })
    return out


def principal() -> int:  # noqa: PLR0915
    ap = argparse.ArgumentParser(description="Replay + trades da Fluxo Estrutural.")
    ap.add_argument("--data", required=True)
    ap.add_argument("--fech-d1", type=float, default=168100.0)
    a = ap.parse_args()

    iso = datetime.date.fromisoformat(a.data)
    DIA, DIA_ISO = iso.strftime("%Y%m%d"), iso.isoformat()
    ini = datetime.datetime.combine(iso, datetime.time(9, 30),
                                    tzinfo=G.TZ)
    fim = datetime.datetime.combine(iso, datetime.time(16, 0),
                                    tzinfo=G.TZ)
    saida = os.path.join(RAIZ, "app", "data", "replay", DIA)

    cur = M.conecta().cursor()
    print(f"lendo {a.data} de {ini:%H:%M} a {fim:%H:%M}…", flush=True)
    ticks, brutos = _consulta(cur, ini, fim)
    print(f"  {len(ticks):,} ticks, {len(brutos):,} níveis", flush=True)

    snaps = G._snapshots(brutos)  # noqa: SLF001
    zonas = G.contador._zonas([(s.bid + s.ask) / 2.0 for s in snaps])  # noqa: SLF001
    print(f"  {len(snaps):,} snapshots, {len(zonas)} zonas", flush=True)

    print("montando colunas…", flush=True)
    ordenadas = G._colunas(ticks, snaps)  # noqa: SLF001
    poc_dia, hvn, lvn = G._volume_profile(  # noqa: SLF001
        [(float(lin), float(v)) for _, lin, v, _, _ in ticks])
    print(f"  {len(ordenadas):,} colunas | POC={poc_dia:.0f}", flush=True)

    # `_blocos` fatia pelos globais INI/FIM do módulo gerar_replay (medido:
    # não recebe a janela por parâmetro). Sem setar, o dia 09 sai com 0
    # blocos — o replay abre vazio.
    G.INI = ini.isoformat()
    G.FIM = fim.isoformat()
    G.DIA, G.DIA_ISO, G.SAIDA = DIA, DIA_ISO, saida
    blocos = G._blocos(ordenadas, saida)  # noqa: SLF001

    # ── estrategia
    print("rodando estrategia…", flush=True)
    _, s = FE.carrega(cur, a.data)
    gaps = FE.gaps_de(s)
    pt, vt, lt = M.estruturas_progressivas(
        pd.DataFrame(ticks, columns=["ts", "last", "volume", "compra", "venda"]))
    ts_t = pd.DatetimeIndex([t[0] for t in ticks])
    pos = np.clip(ts_t.searchsorted(pd.DatetimeIndex(s.index), side="right") - 1,
                  0, len(ticks) - 1)
    p = FE.Parametros()
    tr = FE.roda(s, pt.to_numpy()[pos], vt.to_numpy()[pos], lt.to_numpy()[pos],
                 a.fech_d1, p, gaps)
    print(f"  {len(tr)} trade(s)", flush=True)

    reais = [trade_para_replay(t, k + 1) for k, t in enumerate(tr)]
    ctrl = controle_para_replay(s, p, gaps)

    indice = {
        "dia": DIA_ISO, "symbol": "WINZ26",
        "gerado": datetime.datetime.now(G.TZ).isoformat(timespec="seconds"),
        "refDia": {"poc": poc_dia, "hvn": hvn, "lvn": lvn},
        "perfilDev": G._perfil_dev(ticks),  # noqa: SLF001
        "blocos": blocos,
        "trades": reais + ctrl,
        "origem": ("banco mercado via research/exportar_replay_fluxo.py — "
                   f"{len(reais)} trades fluxo_estrutural + {len(ctrl)} "
                   "aleatorio (controle), NAO aprovados"),
    }
    caminho = os.path.join(saida, "indice.json")
    with open(caminho, "w", encoding="utf-8") as f:
        json.dump(indice, f, separators=(",", ":"), ensure_ascii=False)

    print()
    print("=" * 60)
    print(f"REPLAY: {saida}")
    print(f"  {len(blocos)} blocos, "
          f"{sum(b['colunas'] for b in blocos):,} colunas")
    print(f"  trades: {len(reais)} fluxo_estrutural + {len(ctrl)} aleatorio")
    print(f"  POC {poc_dia:.0f} | indice {caminho}")
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
