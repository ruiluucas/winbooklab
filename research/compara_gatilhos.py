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

def _retornos(disparos, ticks):
    """MFE/MAE, bruto em +5/+10/+15/+30/+60/+180 s e líquido em 7,5 e 2,56 pts.

    `saida_quebra_l1`: zera no primeiro tick em que o nível L1 que ancorou o
    gatilho rompe (p_ask deixa de igual para absorção compra, p_bid para
    venda), em vez de segurar até +180 s. Mede se o stop por nível salva o
    retorno curto da absorção.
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
            row["quebra_l1"] = ruptura if ruptura is not None else fecha(180)
            row["quebrou"] = ruptura is not None
            rows.append(row)
        if not rows:
            res[tipo] = {"n": 0}
            continue
        n = len(rows)
        def media(k):
            return round(sum(r[k] for r in rows) / n, 2)
        out = {
            "n": n,
            "mfe": media("mfe"),
            "mae": media("mae"),
            "p_pos_180": round(sum(1 for r in rows if r["f180"] > 0) / n, 3),
            "quebrou_l1": round(sum(1 for r in rows if r["quebrou"]) / n, 3),
        }
        for h in HORIZONTES:
            out[f"f{h}"] = media(f"f{h}")
        out["quebra_l1"] = media("quebra_l1")
        for c in (7.5, 2.56):
            out[f"l{c}"] = {
                **{f"f{h}": round(out[f"f{h}"] - c, 2) for h in HORIZONTES},
                "quebra_l1": round(out["quebra_l1"] - c, 2),
            }
        res[tipo] = out
    return res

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
        saida = os.path.join(RAIZ, "research",
                             f"compara_gatilhos_{dia}.json")
        with open(saida, "w") as f:
            json.dump(res, f, ensure_ascii=False, indent=1)
        print(f"  -> {saida}", flush=True)
    cur.close()
    conn.close()

if __name__ == "__main__":
    main(sys.argv[1:] or ["2026-12-08"])
