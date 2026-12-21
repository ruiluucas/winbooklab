from __future__ import annotations

"""Compara disparos/sessão dos gatilhos de microestrutura: HEAD (antes) vs
código atual. Read-only no banco e no git.

O que difere entre as duas versões:
  - HEAD: janela=3s (só W), base = _vol_janela capturado na expiração,
    absorção sem âncora de nível e sem limite de ruptura, sem cooldown.
  - Atual: janela de 2W=6s para base [t-6,t-3), mid no início da janela,
    absorção ancorada em p_ask/p_bid + delta_mid em [-10,0]/[0,10] +
    recomposição ou fila maior, cooldown de 3 s por tipo de gatilho.

Uso:  .venv/bin/python research/compara_gatilhos.py 2026-12-08 [2026-12-09]
Saída: research/compara_gatilhos_<dia>.json + resumo no stdout.
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections import Counter

import psycopg2

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "core", "python"))

from winbookcore.dominio.lado import Lado  # noqa: E402
from winbookcore.dominio.mercado import Snapshot, Tick  # noqa: E402

DSN = os.environ.get("DSN")
if not DSN:
    from dotenv import dotenv_values
    _env = dotenv_values(os.path.join(RAIZ, ".env"))
    senha = _env.get("DB_PASSWORD") or ""
    if senha:
        DSN = f"postgresql://postgres:{senha}@127.0.0.1:5435/mercado"
    else:
        DSN = "postgresql://postgres@127.0.0.1:5435/mercado"

VIES = {"absorcao_compra": -1, "absorcao_venda": +1,
        "exaustao_alta": -1, "exaustao_baixa": +1}

BASELINE = "d629f1b"  # último commit antes das correções dos gatilhos

def _carrega_head():
    """Carrega o RastreadorMicroestrutura do BASELINE sob o pacote `headcore`.

    `sys.modules` devolve o módulo atual se o nome for o mesmo — por isso
    copia o pacote do BASELINE e reescreve os imports relativos.
    """
    tmpdir = tempfile.mkdtemp(prefix="wbl_head_")
    proc = subprocess.Popen(["git", "archive", BASELINE,
                             "core/python/winbookcore"],
                            cwd=RAIZ, stdout=subprocess.PIPE)
    subprocess.run(["tar", "-x", "-C", tmpdir], stdin=proc.stdout, check=True)
    proc.wait()
    raiz_pkg = os.path.join(tmpdir, "core", "python")
    shutil.copytree(os.path.join(raiz_pkg, "winbookcore"),
                    os.path.join(raiz_pkg, "headcore"))
    for nome in ("rastreador.py", "microestrutura.py"):
        caminho = os.path.join(raiz_pkg, "headcore", "dominio", nome)
        txt = open(caminho).read()
        txt = txt.replace("from .", "from headcore.dominio.")
        open(caminho, "w").write(txt)
    sys.path.insert(0, raiz_pkg)
    import headcore.dominio.rastreador as mod
    return mod.RastreadorMicroestrutura

def _le_ticks(cur, dia):
    cur.execute("""
        SELECT ts, time_msc, bid, ask, last, volume, lado_inferido, flags_tick
        FROM tick
        WHERE ts::date = %s AND volume > 0
        ORDER BY ts
    """, (dia,))
    return cur.fetchall()

def _le_snapshots(cur, dia):
    cur.execute("""
        SELECT ts, lado, preco, volume
        FROM book
        WHERE ts::date = %s
        ORDER BY ts, lado, nivel
    """, (dia,))
    snaps = {}
    for ts, lado, preco, vol in cur.fetchall():
        snaps.setdefault(ts, []).append((Lado(lado), int(preco), int(vol)))
    return snaps

def _disparos(rastreador, ticks, snaps):
    """Transições None->valor. O cooldown do rastreador já suprime re-display."""
    import bisect
    out = []
    ult_abs = ult_exa = None
    lista = list(snaps.items())
    si = 0
    n = len(ticks)
    for idx in range(n):
        ts, _msc, bid, ask, last, vol, lado, flags = ticks[idx]
        t = ts.timestamp()
        rastreador.empurra_tick(Tick(
            ts=ts, symbol="WINZ26", time_msc=_msc, bid=bid, ask=ask, last=last,
            volume=vol, lado=lado or 0, t_recv_ns=0, flags_tick=flags or 0))
        while si < len(lista) and lista[si][0] <= ts:
            sts, ladder = lista[si]
            if bid > 0 and ask > 0:
                rastreador.empurra_snapshot(Snapshot(
                    ts=sts, t_recv_ns=0, bid=bid, ask=ask, ladder=tuple(ladder)))
            si += 1
        absv = rastreador.absorcao_atual
        exav = rastreador.exaustao_atual
        if absv is not None and ult_abs is None:
            out.append((t, f"absorcao_{absv}"))
        if exav is not None and ult_exa is None:
            out.append((t, f"exaustao_{exav}"))
        ult_abs, ult_exa = absv, exav
    return out

def _retornos(disparos, ticks):  # noqa: PLR0915
    """MFE/MAE, bruto em +5/+10/+15/+30/+60/+180 s e líquido em 7,5 e 2,56 pts.

    `saida_quebra_l1`: zera no primeiro tick em que o nível L1 que ancorou o
    gatilho rompe (p_ask deixa de igual para absorção compra, p_bid para
    venda), em vez de segurar até +180 s. Mede se o stop por nível salva o
    retorno curto da absorção.

    `ret_exec`: retorno em preço executável, não em mid — viés VENDA
    (absorcao_compra, exaustao_alta): vende no bid(t0), recompra no ask(t0+h)
    => bid(t0) - ask(t0+h); viés COMPRA: compra no ask(t0), vende no bid(t0+h)
    => bid(t0+h) - ask(t0). O spread fica embutido; descontar só 2,56 pts de
    emolumentos. Guarda `exec_shop` por recorte de spread: todos,
    spread_fim <= spread_ini, e spread constante 5.0 nas duas pontas.
    """
    import bisect
    tlist = [t[0].timestamp() for t in ticks]
    mids = [(t[0].timestamp(), (t[2] + t[3]) / 2) for t in ticks]
    labs = [(t[0].timestamp(), t[2], t[3]) for t in ticks]  # bid/ask do tick
    HORIZONTES = (5, 10, 15, 30, 60, 180)
    res = {}
    for tipo, vies in VIES.items():
        sel = [d for d in disparos if d[1] == tipo]
        if not sel:
            res[tipo] = {"n": 0}
            continue
        rows = []
        for t0, _ in sel:
            i = bisect.bisect_left(tlist, t0)
            if i >= len(mids) - 1:
                continue
            p0 = mids[i][1]
            bid0 = labs[i][1]
            ask0 = labs[i][2]
            j180 = min(bisect.bisect_left(tlist, t0 + 180), len(mids) - 1)
            seg = mids[i:j180 + 1]
            mov = [vies * (m[1] - p0) for m in seg]
            def fecha(sec):
                j = bisect.bisect_left(tlist, t0 + sec)
                j = min(j, len(mids) - 1)
                return vies * (mids[j][1] - p0)
            def exec_em(sec):
                j = bisect.bisect_left(tlist, t0 + sec)
                j = min(j, len(mids) - 1)
                b1, a1 = labs[j][1], labs[j][2]
                if vies < 0:
                    return bid0 - a1
                return b1 - ask0
            # Saída por quebra do nível L1 ancorado (ask na compra, bid na venda).
            ruptura = None
            for k in range(i + 1, j180 + 1):
                _tb, b, a = labs[k]
                if vies < 0 and a != ask0:   # absorção compra: nível do ask
                    ruptura = vies * (mids[k][1] - p0)
                    break
                if vies > 0 and b != bid0:   # absorção venda: nível do bid
                    ruptura = vies * (mids[k][1] - p0)
                    break
            row = {"mfe": max(mov), "mae": min(mov)}
            for h in HORIZONTES:
                row[f"f{h}"] = fecha(h)
                row[f"exec{h}"] = exec_em(h)
            row["quebra_l1"] = ruptura if ruptura is not None else fecha(180)
            row["quebrou"] = ruptura is not None
            spread_ini = ask0 - bid0
            spread_fim = labs[j180][2] - labs[j180][1]
            row["spread_ini"] = spread_ini
            row["spread_fim"] = spread_fim
            rows.append(row)
        if not rows:
            res[tipo] = {"n": 0}
            continue
        n = len(rows)
        def media(k, rs=None):
            rs = rows if rs is None else rs
            if not rs:
                return 0.0
            return round(sum(r[k] for r in rs) / len(rs), 2)
        out = {
            "n": n,
            "mfe": media("mfe"),
            "mae": media("mae"),
            "p_pos_180": round(sum(1 for r in rows if r["f180"] > 0) / n, 3),
            "quebrou_l1": round(sum(1 for r in rows if r["quebrou"]) / n, 3),
        }
        for h in HORIZONTES:
            out[f"f{h}"] = media(f"f{h}")
            out[f"exec{h}"] = media(f"exec{h}")
        out["quebra_l1"] = media("quebra_l1")
        recortes = {
            "todos": rows,
            "sf_le_si": [r for r in rows if r["spread_fim"] <= r["spread_ini"]],
            "sf5_si5": [r for r in rows
                        if r["spread_ini"] == 5.0 and r["spread_fim"] == 5.0],
        }
        out["exec_shop"] = {}
        for nome, rs in recortes.items():
            out["exec_shop"][nome] = {
                "n": len(rs),
                "exec30": media("exec30", rs) if rs else 0.0,
                "exec60": media("exec60", rs) if rs else 0.0,
                "exec180": media("exec180", rs) if rs else 0.0,
                "f30": media("f30", rs) if rs else 0.0,
                "f180": media("f180", rs) if rs else 0.0,
            }
        for c in (7.5, 2.56):
            out[f"l{c}"] = {
                **{f"f{h}": round(out[f"f{h}"] - c, 2) for h in HORIZONTES},
                "quebra_l1": round(out["quebra_l1"] - c, 2),
                **{f"exec{h}": round(out[f"exec{h}"] - c, 2)
                   for h in HORIZONTES},
            }
        res[tipo] = out
    return res

def _placebo(ticks, snaps_zona, passo_s: float = 60.0,
             HORIZONTES=(30, 180)):
    """Placebo pareado: pontos sem disparo em dist_zona <= 15 e spread == 5.

    Amostra a cada 60 s um instante de calendário (índice do tick mais
    próximo do múltiplo de 60 s), mede o que teria custado abrir comprado e
    vendido a mercado naquele instante; serve de linha de base de zona.

    `snaps_zona`: função bool(ts) -> está na zona (passada pelo chamador
    que tem o perfil), ou lista ordenada de timestamps na zona.
    """
    import bisect
    tlist = [t[0].timestamp() for t in ticks]
    labs = [(t[0].timestamp(), t[2], t[3]) for t in ticks]
    zona_lista = sorted(snaps_zona)
    if not zona_lista:
        return {"n": 0}
    bid_rows = {"compra": {h: [] for h in HORIZONTES},
                "venda": {h: [] for h in HORIZONTES}}
    t_ini = tlist[0]
    t_fim = tlist[-1]
    t = t_ini + passo_s
    n = 0
    while t <= t_fim - 180.0:
        jz = bisect.bisect_left(zona_lista, t)
        if jz < len(zona_lista) and zona_lista[jz] <= t + 1.0:
            i = bisect.bisect_left(tlist, t)
            if i < len(labs) - 1:
                b0, a0 = labs[i][1], labs[i][2]
                if (a0 - b0) == 5.0:
                    n += 1
                    for h in HORIZONTES:
                        j = min(bisect.bisect_left(tlist, t + h),
                                len(labs) - 1)
                        b1, a1 = labs[j][1], labs[j][2]
                        bid_rows["compra"][h].append(b1 - a0)   # compra a mercado, vende no bid
                        bid_rows["venda"][h].append(b0 - a1)    # vende a mercado, recompra no ask
        t += passo_s
    out = {"n": n}
    for lado in bid_rows:
        for h in HORIZONTES:
            vals = bid_rows[lado][h]
            out[f"{lado}_{h}"] = (round(sum(vals) / len(vals), 2)
                                  if vals else 0.0)
    return out

def _zona_timestamps(ticks, snaps, Classe, distancia_zonas):
    """Timestamps de tick cujo mid cai a <= 15 do perfil de sessão do dia.

    Reusa a própria classe: empurra ticks (para o perfil) e, a cada tick,
    testa o mid contra `_zonas()` — mesma regra do detector. Só marca
    pontos com spread == 5.0 (o placebo exige) para não inflar.
    """
    r = Classe()
    lista = list(snaps.items())
    si = 0
    zts = []
    for ts, _m, bid, ask, last, vol, lado, flags in ticks:
        r.empurra_tick(Tick(ts=ts, symbol="WINZ26", time_msc=_m, bid=bid,
                            ask=ask, last=last, volume=vol, lado=lado or 0,
                            t_recv_ns=0, flags_tick=flags or 0))
        while si < len(lista) and lista[si][0] <= ts:
            sts, ladder = lista[si]
            if bid > 0 and ask > 0:
                r.empurra_snapshot(Snapshot(ts=sts, t_recv_ns=0, bid=bid,
                                            ask=ask, ladder=tuple(ladder)))
            si += 1
        if bid > 0 and ask > 0 and (ask - bid) == 5.0:
            z = r._zonas()
            if z and distancia_zonas((bid + ask) / 2.0, z) <= 15.0:
                zts.append(ts.timestamp())
    return zts

def _roda(Classe, ticks, snaps):
    r = Classe()
    d = _disparos(r, ticks, snaps)
    return d, Counter(x[1] for x in d), _retornos(d, ticks)

def main(dias):
    print("conectando...", flush=True)
    conn = psycopg2.connect(DSN)
    cur = conn.cursor()
    Antiga = _carrega_head()
    from winbookcore.dominio.rastreador import RastreadorMicroestrutura as Nova
    from winbookcore.dominio.microestrutura import distancia_zonas
    for dia in dias:
        print(f"lendo {dia}...", flush=True)
        ticks = _le_ticks(cur, dia)
        snaps = _le_snapshots(cur, dia)
        print(f"  {len(ticks)} ticks, {len(snaps)} snapshots", flush=True)
        res = {"dia": dia, "ticks": len(ticks), "snaps": len(snaps),
               "versao": {}}
        for rot, Classe in (("antigo", Antiga), ("novo", Nova)):
            print(f"  rodando {rot}...", flush=True)
            d, c, ret = _roda(Classe, ticks, snaps)
            res["versao"][rot] = {
                "total": len(d), "por_tipo": dict(c),
                "retorno": ret,
                "disparos": [(round(t, 3), tipo) for t, tipo in d],
            }
            print(f"    {rot}: {len(d)} disparos {dict(c)}", flush=True)
            if rot == "novo":
                zts = _zona_timestamps(ticks, snaps, Classe, distancia_zonas)
                res["placebo"] = _placebo(ticks, zts)
                print(f"    placebo: {res['placebo']}", flush=True)
        saida = os.path.join(RAIZ, "research",
                             f"compara_gatilhos_{dia}.json")
        with open(saida, "w") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        print(f"  -> {saida}", flush=True)
    cur.close()
    conn.close()

if __name__ == "__main__":
    main(sys.argv[1:] or ["2026-12-08"])
