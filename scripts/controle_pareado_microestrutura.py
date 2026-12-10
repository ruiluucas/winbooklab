from __future__ import annotations

import argparse
import bisect
import json
import math
import os
import random
import sys
from collections import defaultdict
from datetime import datetime, timedelta, timezone

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(AQUI, "..", "core", "python"))
sys.path.insert(0, AQUI)

import calibrar_microestrutura as cal  # noqa: E402

BRT = timezone(timedelta(hours=-3))

HORIZONTES = (15, 30, 60, 180)
N_CONTROLE = 50
SEMENTE = 20261121
BUCKET_MIN = 30
JANELA_EXCLUSAO_S = 180

DIRECAO = {
    "absorcao_compra": -1,
    "absorcao_venda": -1,
    "exaustao_alta": +1,
    "exaustao_baixa": -1,
}

def _bucket(ts: datetime) -> int:
    return ts.hour * 2 + (ts.minute // BUCKET_MIN)

def _chave_dia(ts: datetime) -> str:
    return ts.date().isoformat()

def _indice_tempo(ticks):
    return [t[0].timestamp() for t in ticks]

def _preco_em(ticks, tempos, t_alvo: float):
    i = bisect.bisect_left(tempos, t_alvo)
    if i >= len(ticks):
        return None
    return float(ticks[i][3])

def _retorno(ticks, tempos, ts: float, h: int, direcao: int):
    p0 = _preco_em(ticks, tempos, ts)
    p1 = _preco_em(ticks, tempos, ts + h)
    if p0 is None or p1 is None:
        return None
    return (p1 - p0) * direcao

def _detecta(cur, data, excluir=None):
    from winbookcore.dominio.mercado import Snapshot, Tick
    from winbookcore.dominio.rastreador import RastreadorMicroestrutura

    eventos, ticks = cal._carrega_dia(cur, data)
    if excluir:
        def _dentro(ts):
            return any(ini <= ts < fim for ini, fim in excluir)
        antes = len(eventos)
        eventos = [e for e in eventos if not _dentro(e[0])]
        print(f"    [excluir] {antes - len(eventos)} snapshots fora "
              f"({len(eventos)} restantes) ", end="", flush=True)
    if not eventos:
        return [], [], None, []

    rast = RastreadorMicroestrutura()
    disparos = []
    idx_tick = 0
    ultimo_preco = None
    ultimo_mid = None
    ultimo_ofi = 0.0
    ultimo_micro = None

    for ts, tipo, dado in eventos:
        antes_abs = rast.absorcao_atual
        antes_exa = rast.exaustao_atual
        if tipo == "tick":
            bid, ask, last, vol, lado, msc = dado
            t = Tick(ts=ts, symbol=cal.SYM, time_msc=int(msc or 0),
                     bid=float(bid), ask=float(ask), last=float(last),
                     volume=float(vol), lado=int(lado or 0), t_recv_ns=1)
            rast.empurra_tick(t)
            ultimo_preco = float(last)
            ultimo_mid = (float(bid) + float(ask)) / 2
            while idx_tick < len(ticks) and ticks[idx_tick][0] <= ts:
                idx_tick += 1
        else:
            bid, ask, ladder = dado
            snap = Snapshot(ts=ts, t_recv_ns=1, bid=float(bid), ask=float(ask),
                            ladder=ladder)
            rast.empurra_snapshot(snap)
            ultimo_mid = snap.mid
            from winbookcore.dominio.microestrutura import microprice
            ultimo_micro = microprice(snap)
            ultimo_ofi = rast.ofi.soma(1.0, ts.timestamp())

        novo_abs, novo_exa = rast.absorcao_atual, rast.exaustao_atual
        achado = None
        if novo_abs and novo_abs != antes_abs:
            achado = f"absorcao_{novo_abs}"
        elif novo_exa and novo_exa != antes_exa:
            achado = f"exaustao_{novo_exa}"
        if achado is None:
            continue
        if ultimo_preco is None:
            continue
        disparos.append({
            "tipo": achado,
            "ts": ts,
            "preco": ultimo_preco,
            "mid": ultimo_mid,
            "ofi_1s": ultimo_ofi,
            "microprice": ultimo_micro,
        })

    r = rast.sessao.resumo()
    return disparos, ticks, r, rast

def _contexto(d, resumo):
    dentro = None
    if resumo and resumo.val is not None and resumo.vah is not None:
        dentro = resumo.val <= d["preco"] <= resumo.vah
    return {"va": "dentro" if dentro else "fora" if dentro is not None else "?"}

def _conflui(d) -> bool:
    mp, mid = d.get("microprice"), d.get("mid")
    if mp is None or mid is None:
        return False
    dir_esperada = DIRECAO.get(d["tipo"], 0)
    if dir_esperada < 0:
        return d["ofi_1s"] < 0 and mp < mid
    if dir_esperada > 0:
        return d["ofi_1s"] > 0 and mp > mid
    return False

def _tstat(vals):
    n = len(vals)
    if n < 2:
        return None, None
    m = sum(vals) / n
    var = sum((x - m) ** 2 for x in vals) / (n - 1)
    if var <= 0:
        return m, None
    return m, m / math.sqrt(var / n)

def _media(vals):
    v = [x for x in vals if x is not None]
    return sum(v) / len(v) if v else None

def processa(cur, data, rng: random.Random, excluir=None):
    disparos, ticks, resumo, _ = _detecta(cur, data, excluir=excluir)
    if not disparos:
        return None
    tempos = _indice_tempo(ticks)

    por_bucket = defaultdict(list)
    for t in ticks:
        por_bucket[_bucket(t[0])].append(t[0].timestamp())
    buckets = {k: sorted(v) for k, v in por_bucket.items()}

    saida = []
    for d in disparos:
        ts = d["ts"].timestamp()
        bk = _bucket(d["ts"])
        pool = buckets.get(bk, [])
        if len(pool) < 5:
            continue
        ctx = _contexto(d, resumo)
        amostra = []
        tentativas = 0
        while len(amostra) < N_CONTROLE and tentativas < N_CONTROLE * 20:
            tentativas += 1
            c = rng.choice(pool)
            if abs(c - ts) <= JANELA_EXCLUSAO_S:
                continue
            amostra.append(c)
        if not amostra:
            continue
        linha = {"tipo": d["tipo"], "data": str(data), "va": ctx["va"],
                 "conflui": _conflui(d), "ts": ts, "preco": d["preco"]}
        for h in HORIZONTES:
            linha[f"ev{h}"] = _retorno(ticks, tempos, ts, h, DIRECAO[d["tipo"]])
            ctr = [_retorno(ticks, tempos, c, h, DIRECAO[d["tipo"]])
                   for c in amostra]
            ctr = [x for x in ctr if x is not None]
            linha[f"ct{h}"] = _media(ctr)
        saida.append(linha)
    return saida

def _tabela(linhas, titulo):
    print(f"\n=== {titulo}  (n={len(linhas)}) ===")
    if not linhas:
        print("  sem eventos")
        return
    print(f"  {'horizonte':<12}{'evento':>9}{'controle':>10}{'ALPHA':>9}{'t':>8}")
    for h in HORIZONTES:
        ev = _media([x[f"ev{h}"] for x in linhas])
        ct = _media([x[f"ct{h}"] for x in linhas])
        if ev is None or ct is None:
            continue
        alpha = ev - ct
        pares = [x[f"ev{h}"] - x[f"ct{h}"] for x in linhas
                 if x[f"ev{h}"] is not None and x[f"ct{h}"] is not None]
        _, t = _tstat(pares)
        marca = "  ***" if (t is not None and abs(t) >= 2.0) else ""
        print(f"  {str(h)+'s':<12}{ev:>+9.1f}{ct:>+10.1f}{alpha:>+9.1f}"
              f"{(f'{t:+.2f}' if t is not None else '  --'):>8}{marca}")

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="16,17,18")
    ap.add_argument("--json", default="")
    ap.add_argument("--excluir", default="",
                    help="janelas a descartar, formato HH:MM-HH:MM[,HH:MM-HH:MM]. "
                         "Ex.: --excluir 09:48-10:30 (buraco de bateria em 24/11). "
                         "Ticks e snapshots dentro da janela saem ANTES da detecção.")
    a = ap.parse_args()

    excluir = []
    if a.excluir:
        for par in a.excluir.split(","):
            ini_s, fim_s = par.strip().split("-")
            excluir.append((ini_s.strip(), fim_s.strip()))
        print(f"janelas excluídas: {excluir}")

    cur = cal._conecta().cursor()
    rng = random.Random(SEMENTE)
    todas = []
    for d in [int(x) for x in a.dias.split(",")]:
        data = cal._dia_alvo(cur, d)
        if data is None:
            continue
        janelas = [(datetime.combine(data, datetime.strptime(i, "%H:%M").time(), BRT),
                    datetime.combine(data, datetime.strptime(f, "%H:%M").time(), BRT))
                   for i, f in excluir] if excluir else None
        print(f"\n{data} (detectando…) ", end="", flush=True)
        linhas = processa(cur, data, rng, excluir=janelas)
        if not linhas:
            print("sem eventos")
            continue
        print(f"{len(linhas)} disparos")
        todas.extend(linhas)

    print(f"\n{'='*70}")
    print(f"CONTROLE PAREADO — mesmo dia, mesmo bucket de {BUCKET_MIN} min")
    print(f"N controle por evento: {N_CONTROLE} | semente: {SEMENTE}")
    print(f"alpha > 0 = o detector acertou mais que o acaso")

    for tipo in ("absorcao_compra", "absorcao_venda",
                 "exaustao_alta", "exaustao_baixa"):
        sub = [x for x in todas if x["tipo"] == tipo]
        _tabela(sub, tipo.upper())

    print(f"\n{'='*70}\nRECORTE: VALUE AREA")
    for tipo in ("absorcao_compra", "absorcao_venda"):
        sub = [x for x in todas if x["tipo"] == tipo]
        _tabela([x for x in sub if x["va"] == "dentro"],
                f"{tipo.upper()} — DENTRO da VA (rotação)")
        _tabela([x for x in sub if x["va"] == "fora"],
                f"{tipo.upper()} — FORA da VA (rompimento)")

    print(f"\n{'='*70}\nRECORTE: CONFLUÊNCIA (OFI + microprice a favor)")
    for tipo in ("absorcao_compra", "absorcao_venda"):
        sub = [x for x in todas if x["tipo"] == tipo and x["conflui"]]
        _tabela(sub, f"{tipo.upper()} — COM confluência")

    if a.json:
        json.dump(todas, open(a.json, "w"), default=str, indent=1)
        print(f"\nJSON: {a.json}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
