"""M4 — REPOSICAO APARENTE DO BOOK.

NAO e iceberg. Sem MBO, nao se distingue uma ordem grande de varias pequenas.
Mede-se apenas: o volume exibido no nivel 1 caiu e voltou em <= 200 ms.

DEFINICOES CONGELADAS (ver relatorio; resumo):
  consumo   : vol(nivel 1) <= 30% do snapshot anterior, com MESMO preco
  reposicao : vol volta a >= 50% do original, dt <= 0,2 s do consumo
  T_obs     : ts do snapshot QUE MOSTRA a reposicao (nunca o do consumo)
  retorno   : mid(T_obs + H ticks) - mid(T_obs)
  executavel: primeiro tick com ts >= T_obs + 50 ms

POR QUE T_obs E O SNAPSHOT DA REPOSICAO
    A reposicao so existe no dado quando o snapshot que a revela chega.
    Medir a partir do consumo incluiria o periodo da propria reposicao no
    retorno: look-ahead. O preco disso: perdemos os primeiros ~200 ms do
    movimento. Se o efeito for todo rapido, nao sera visivel — e isso e um
    resultado, nao um defeito de medicao.

SENSIBILIDADE
    Rodam-se 3 limiares de consumo (20/30/50%) e 2 de reposicao (50/80%).
    Reportado como CONTAGEM e media, mas a decisao usa o congelado (30/50).
    Rodar todos e escolher o melhor seria otimizar.
"""
import json
import os
import sys
from collections import defaultdict
from datetime import datetime

import psycopg  # psycopg3 (02/12/2026), era psycopg2

HORIZONTES = [20, 60, 300]
LATENCIA_S = 0.05
CONSUMO_PADRAO = 0.30
REPOSICAO_PADRAO = 0.50
JANELA_S = 0.20
TOL_DIA = 0.2      # intervalo mediano maximo entre snapshots

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()


def elegibilidade(dia):
    cur.execute("""
    with s as (select ts from book where symbol='WINZ26'
               and ts>=%s::date+time '10:00' and ts<%s::date+time '17:00' group by ts),
    t as (select ts, ts - lag(ts) over (order by ts) dt from s)
    select percentile_cont(0.5) within group (order by extract(epoch from dt))
    from t where dt is not null
    """, (dia, dia))
    r = cur.fetchone()[0]
    return float(r) if r is not None else None


def carrega_book(dia):
    """Snapshots com nivel 1 de cada lado (preco + volume)."""
    cur.execute("""
    with s as (
      select ts,
             max(case when lado=2 then preco end) bid,
             max(case when lado=2 then volume end) vbid,
             min(case when lado=1 then preco end) ask,
             min(case when lado=1 then volume end) vask
      from book where symbol='WINZ26'
        and ts>=%s::date+time '10:00' and ts<%s::date+time '17:00'
      group by ts)
    select ts, bid, vbid, ask, vask from s
    where bid is not null and ask is not null
    order by ts
    """, (dia, dia))
    return [{"ts": r[0], "bid": float(r[1]), "vbid": float(r[2]),
             "ask": float(r[3]), "vask": float(r[4])}
            for r in cur.fetchall()]


def carrega_ticks(dia):
    cur.execute("""
    select ts, bid, ask from tick where symbol='WINZ26'
      and bid>0 and ask>0 and ask>bid
      and ts>=%s::date+time '10:00' and ts<%s::date+time '17:00'
    order by ts
    """, (dia, dia))
    return [{"ts": r[0], "mid": (float(r[1]) + float(r[2])) / 2.0}
            for r in cur.fetchall()]


def encontra_reposicoes(snaps, lim_consumo, lim_reposicao, janela=JANELA_S):
    """Devolve eventos (ts_obs, direcao, lado)."""
    ev = []
    for k in range(1, len(snaps) - 1):
        s0 = snaps[k - 1]
        s1 = snaps[k]
        dt01 = (s1["ts"] - s0["ts"]).total_seconds()
        if dt01 > janela:
            continue

        for lado, chave_p, chave_v in (("bid", "bid", "vbid"), ("ask", "ask", "vask")):
            v0, v1 = s0[chave_v], s1[chave_v]
            if not v0 or not v1:
                continue
            if s1[chave_p] != s0[chave_p]:
                continue
            if v1 > v0 * lim_consumo:
                continue          # nao foi consumido

            # procura reposicao nos proximos snapshots dentro da janela
            for j in range(k + 1, min(k + 30, len(snaps))):
                sj = snaps[j]
                dt = (sj["ts"] - s1["ts"]).total_seconds()
                if dt > janela:
                    break
                if sj[chave_p] != s0[chave_p]:
                    break
                if sj[chave_v] >= v0 * lim_reposicao:
                    # lado bid repoe -> aposta em ALTA; ask repoe -> BAIXA
                    direc = +1 if lado == "bid" else -1
                    ev.append({
                        "ts_obs": sj["ts"],
                        "ts_consumo": s1["ts"],
                        "lado": lado,
                        "direcao": direc,
                        "vol_orig": v0,
                        "vol_apos_consumo": v1,
                        "vol_reposto": sj[chave_v],
                        "dt_reposicao_s": (sj["ts"] - s1["ts"]).total_seconds(),
                        "dt_total_s": (sj["ts"] - s0["ts"]).total_seconds(),
                    })
                    break
    # dedup: dois eventos a menos de 1 s contam como um
    out, ultimo = [], None
    for e in ev:
        if ultimo is not None and (e["ts_obs"] - ultimo).total_seconds() < 1.0:
            continue
        out.append(e)
        ultimo = e["ts_obs"]
    return ev, out


def retorno_em(ticks, ts_alvo, h):
    """Mid em ts>=alvo, e h ticks depois."""
    import bisect
    chaves = [t["ts"] for t in ticks]
    i = bisect.bisect_left(chaves, ts_alvo)
    if i >= len(ticks):
        return None
    j = i + h
    if j >= len(ticks):
        return None
    return ticks[j]["mid"] - ticks[i]["mid"]


def estat(vals):
    if not vals:
        return None
    v = sorted(vals)
    m = sum(v) / len(v)
    sd = (sum((x - m) ** 2 for x in v) / max(1, len(v) - 1)) ** 0.5
    return {"n": len(v), "media": m, "mediana": v[len(v) // 2], "sd": sd,
            "p10": v[len(v) // 10], "p90": v[9 * len(v) // 10]}


# ------------------------------------------------------------------ roda
cur.execute("select distinct date_trunc('day',ts)::date d from book where symbol='WINZ26' order by 1")
dias = [r[0] for r in cur.fetchall()]

res = {"elegibilidade": {}, "por_dia": {}, "sensibilidade": {}, "placebo": {}}

print("=" * 78)
print("M4 — REPOSICAO APARENTE · elegibilidade")
print("=" * 78)
eleg = []
for d in dias:
    tol = elegibilidade(d)
    res["elegibilidade"][str(d)] = tol
    ok = tol is not None and tol <= TOL_DIA
    print(f"  {d}: intervalo mediano {tol if tol is None else round(tol,3)}s "
          f"-> {'ELEGIVEL' if ok else 'EXCLUIDO'}")
    if ok:
        eleg.append(d)

print(f"\ndias elegiveis: {[str(d) for d in eleg]}")

for d in eleg:
    snaps = carrega_book(d)
    ticks = carrega_ticks(d)
    if len(snaps) < 100 or len(ticks) < 100:
        continue

    ev, indep = encontra_reposicoes(snaps, CONSUMO_PADRAO, REPOSICAO_PADRAO)
    info = {"n_bruto": len(ev), "n_indep": len(indep),
            "n_snaps": len(snaps), "n_ticks": len(ticks), "h": {}, "placebo": {}}

    for h in HORIZONTES:
        rs = []
        for e in indep:
            r = retorno_em(ticks, e["ts_obs"], h)
            if r is not None:
                rs.append(r * e["direcao"])
        if rs:
            info["h"][str(h)] = estat(rs)

        # executavel: T_obs + 50 ms
        from datetime import timedelta
        rs2 = []
        for e in indep:
            r = retorno_em(ticks, e["ts_obs"] + timedelta(seconds=LATENCIA_S), h)
            if r is not None:
                rs2.append(r * e["direcao"])
        if rs2:
            info[h] = {"exec": estat(rs2)}
            info["h"][str(h)]["exec"] = estat(rs2)

    # placebo: reposicoes com o MESMO volume original, mas 5 min depois
    from datetime import timedelta
    plac = []
    for e in indep[:2000]:
        r = retorno_em(ticks, e["ts_obs"] + timedelta(minutes=5), 60)
        if r is not None:
            plac.append(r * e["direcao"])
    info["placebo"]["60"] = estat(plac)

    res["por_dia"][str(d)] = info
    print(f"\n{d}: snaps={len(snaps):,} ticks={len(ticks):,}")
    print(f"  reposicoes: bruto={info['n_bruto']:,} independentes={info['n_indep']:,}")
    taxa = 100 * info["n_indep"] / max(1, info["n_snaps"])
    print(f"  taxa: {taxa:.2f}% dos snapshots geram reposicao independente")
    for h in HORIZONTES:
        x = info["h"].get(str(h))
        if x:
            ex = x.get("exec") or {}
            print(f"  fwd{h:>3}t: media {x['media']:+7.2f} mediana {x['mediana']:+6.1f} "
                  f"sd {x['sd']:6.1f} n={x['n']} | exec50ms "
                  f"{ex.get('media', 0):+6.2f}")
    p = info["placebo"].get("60")
    if p:
        print(f"  placebo fwd60: media {p['media']:+7.2f} n={p['n']}")

# ---- sensibilidade (CONTAGEM apenas, nao selecao) ----
print("\n" + "=" * 78)
print("SENSIBILIDADE — contagem apenas, decisao usa 30%/50%")
print("=" * 78)
for d in eleg[:1]:
    snaps = carrega_book(d)
    ticks = carrega_ticks(d)
    print(f"  dia {d}:")
    for c in (0.20, 0.30, 0.50):
        for rp in (0.50, 0.80):
            ev, ind = encontra_reposicoes(snaps, c, rp)
            print(f"    consumo<={c:.0%} reposicao>={rp:.0%}: bruto={len(ev):,} indep={len(ind):,}")
            res["sensibilidade"][f"{d}_{c}_{rp}"] = {"bruto": len(ev), "indep": len(ind)}

with open("/tmp/m4.json", "w") as f:
    json.dump(res, f, indent=1, default=str)
print("\n/tmp/m4.json")
cn.close()
