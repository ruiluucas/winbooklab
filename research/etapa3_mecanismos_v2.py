"""ETAPA 3 — Mecanismos, versao 2 (criterios calibrados pela distribuicao).

POR QUE A VERSAO 1 FALHOU
    - absorcao: 3 eventos. O criterio "eff < 0.5" era quase impossivel com
      o volume tipico (p50 = 93 contratos / 3 s).
    - exaustao: 32.441 eventos. O criterio "eff caiu pela metade" pega toda
      micropausa; 33% dos instantes tem eficiencia ZERO. Nao e exaustao.
    - cooldown declarado e nunca aplicado -> eventos sobrepostos contados
      varias vezes.

CORRECAO
    Cada criterio e definido em PERCENTIL da propria distribuicao do dia.
    Isso nao e otimizacao de threshold: e usar o quantil para separar o
    topo da cauda do normal. O percentil e DECLARADO e unico.

DEFINICOES (congeladas, 20/11/2026, antes de ver retorno)
    ABSORCAO
        t_obs  = tick i
        preco dentro de tol de POC ou HVN historico
        perc_delta(i) >= p95 do dia      (agressao direcional intensa)
        perc_eff(i)   <= p40 do dia      (preco quase nao anda)
        volume da janela >= p75 do dia   (ha volume, nao e thin market)

    EXAUSTAO  (distinta de absorcao: NAO exige referencia)
        t_obs  = tick i
        eficiencia caiu para <= 30% da eficiencia da janela anterior
        janela anterior teve volume >= p75
        janela atual tem volume >= p75   (fluxo continua, preco nao)
        preco se moveu >= 30 pts nas ultimas 2 janelas (houve movimento)

    ROMPIMENTO
        t_obs  = tick i
        preco cruza nivel de HVN ou LVN historico entre i-1 e i
        |delta| da janela >= p90 do dia
        preco segue alem do nivel no tick seguinte

    REJEICAO
        t_obs  = tick i (o tick do retorno)
        preco tocou referencia (<= tol) em i-2
        avancou para dentro em i-1
        retornou em i
        delta da janela tem sinal OPOSTO ao avanco

    COOLDOWN aplicado: 60 ticks entre eventos do MESMO mecanismo.

FONTE ... wbl-db (tick + book), WINZ26
JANELA .. 17 e 18/11 (16/11 nao tem referencia historica de D-1)
SAIDA ... /tmp/etapa3_v2.json
"""
import json
import os
import sys
from collections import defaultdict
from datetime import timedelta

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18")
SAIDA = "/tmp/etapa3_v2.json"

BAD_INI = "2026-11-18 14:45:00-03"
BAD_FIM = "2026-11-18 14:46:15-03"

HORIZONTES = (20, 60, 300)
PREGAO = (10, 17)

P = {
    "janela_s": 3.0,
    "janela_exa_s": 15.0,
    "tol_poc": 5.0,
    "tol_hvn": 10.0,
    "tol_lvn": 10.0,
    "cooldown": 60,
    "p_delta_abs": 95,     # absorcao: agressao no top 5%
    "p_eff_abs": 40,       # absorcao: eficiencia nos 40% menores
    "p_vol_min": 75,       # piso de volume
    "p_delta_romp": 90,    # rompimento
    "razao_exa": 0.30,     # exaustao: eficiencia <= 30% da anterior
    "mov_min_exa": 30.0,   # exaustao: precisa ter havido movimento
}


def conecta():
    return psycopg.connect(DSN, connect_timeout=5)


def carrega():
    cn = conecta()
    cur = cn.cursor()
    cur.execute(f"""
      select (ts at time zone '{TZ}')::date d, ts, last, volume, lado_inferido
      from tick
      where symbol=%s and volume>0 and last>0 and (last::bigint %% 5)=0
        and not (ts between %s and %s)
        and (ts at time zone '{TZ}')::date = any(%s::date[])
      order by ts""", (SYM, BAD_INI, BAD_FIM, list(DIAS)))
    por_dia = defaultdict(list)
    for d, ts, preco, vol, lado in cur.fetchall():
        por_dia[str(d)].append({"ts": ts, "preco": float(preco),
                                "vol": float(vol), "lado": int(lado)})
    cn.close()
    return por_dia


def zonas_ref(ticks):
    vol = defaultdict(float)
    for t in ticks:
        vol[t["preco"]] += t["vol"]
    if not vol:
        return None
    precos = sorted(vol)
    total = sum(vol.values())
    poc = max(vol, key=lambda k: vol[k])
    media = total / len(precos)
    meta = total * 0.70
    acum = vol[poc]
    lo = hi = precos.index(poc)
    while acum < meta and (lo > 0 or hi < len(precos) - 1):
        vb = vol[precos[lo - 1]] if lo > 0 else -1
        va = vol[precos[hi + 1]] if hi < len(precos) - 1 else -1
        if va >= vb and hi < len(precos) - 1:
            hi += 1
            acum += vol[precos[hi]]
        elif lo > 0:
            lo -= 1
            acum += vol[precos[lo]]
        else:
            break
    hvn, lvn = [], []
    for i in range(3, len(precos) - 3):
        v = vol[precos[i]]
        esq = [vol[precos[i - k]] for k in (1, 2, 3)]
        dir_ = [vol[precos[i + k]] for k in (1, 2, 3)]
        if v >= 2.0 * media and all(v > x for x in esq + dir_):
            if ((esq[0] > esq[1] > esq[2]) and (dir_[0] > dir_[1] > dir_[2])) or v >= 3.0 * media:
                hvn.append(precos[i])
        if v <= 0.4 * media and all(v < x for x in esq + dir_):
            if ((esq[0] < esq[1] < esq[2]) and (dir_[0] < dir_[1] < dir_[2])) or v <= 0.2 * media:
                lvn.append(precos[i])
    return {"poc": poc, "val": precos[lo], "vah": precos[hi],
            "hvn": sorted(hvn), "lvn": sorted(lvn)}


def janela(ticks, i, seg):
    t0 = ticks[i]["ts"] - timedelta(seconds=seg)
    j = i
    while j > 0 and ticks[j]["ts"] >= t0:
        j -= 1
    return j, ticks[j:i]


def pct(vals, p):
    if not vals:
        return None
    s = sorted(vals)
    return s[min(len(s) - 1, int(p / 100.0 * len(s)))]


def main():
    print("=" * 78)
    print("ETAPA 3 v2 — MECANISMOS COM CRITERIO EM PERCENTIL")
    print("=" * 78)
    print("\nparametros (congelados antes de ver retorno):")
    for k, v in P.items():
        print(f"  {k:16s} = {v}")

    ticks_d = carrega()

    # indice de referencias: cada dia usa o perfil do dia ANTERIOR
    refs = {}
    for d in DIAS:
        refs[d] = zonas_ref(ticks_d.get(d, []))

    print("\nreferencias (perfil congelado de D-1):")
    for k in range(1, len(DIAS)):
        d, dref = DIAS[k], DIAS[k - 1]
        z = refs.get(dref)
        if z:
            print(f"  {d} usa {dref}: POC={z['poc']:.0f} "
                  f"HVN={len(z['hvn'])} LVN={len(z['lvn'])} VA={z['val']:.0f}..{z['vah']:.0f}")

    saida = {"params": P, "eventos": {}, "controle": {}}

    for k in range(1, len(DIAS)):
        d, dref = DIAS[k], DIAS[k - 1]
        ref = refs.get(dref)
        ticks = ticks_d.get(d, [])
        if not ref or not ticks:
            continue

        print("\n" + "─" * 74)
        print(f"{d} — construindo eventos")
        print("─" * 74)

        # ── 1. distribuicao do dia (para os percentis)
        effs, vols, deltas = [], [], []
        pre = {}
        for i in range(1, len(ticks)):
            if not (PREGAO[0] <= ticks[i]["ts"].hour < PREGAO[1]):
                continue
            j0, jan = janela(ticks, i, P["janela_s"])
            if len(jan) < 3:
                continue
            vol = sum(x["vol"] for x in jan)
            if vol <= 0:
                continue
            desl = abs(ticks[i]["preco"] - jan[0]["preco"])
            dl = sum(x["vol"] if x["lado"] > 0 else -x["vol"] if x["lado"] < 0 else 0
                     for x in jan)
            effs.append(desl / vol)
            vols.append(vol)
            deltas.append(abs(dl))
            pre[i] = (effs[-1], vol, dl, desl)

        if not pre:
            continue
        lim_delta = pct(deltas, P["p_delta_abs"])
        lim_eff = pct(effs, P["p_eff_abs"])
        lim_vol = pct(vols, P["p_vol_min"])
        lim_delta_r = pct(deltas, P["p_delta_romp"])
        print(f"  percentis do dia: |delta|p{P['p_delta_abs']}={lim_delta:.0f}  "
              f"eff p{P['p_eff_abs']}={lim_eff:.4f}  vol p{P['p_vol_min']}={lim_vol:.0f}  "
              f"|delta|p{P['p_delta_romp']}={lim_delta_r:.0f}")

        ev = {m: [] for m in ("absorcao", "exaustao", "rompimento", "rejeicao")}
        ctrl = []
        ult = {m: -10**9 for m in ev}

        for i in sorted(pre):
            eff, vol, dl, desl = pre[i]
            t = ticks[i]
            preco = t["preco"]
            d_poc = abs(preco - ref["poc"])
            d_hvn = min([abs(preco - x) for x in ref["hvn"]], default=1e9)
            d_lvn = min([abs(preco - x) for x in ref["lvn"]], default=1e9)
            no_ref = d_poc <= P["tol_poc"] or d_hvn <= P["tol_hvn"]

            base = {
                "dia": d, "i": i, "ts": t["ts"].isoformat(), "preco": preco,
                "dist_poc": d_poc, "dist_hvn": d_hvn, "dist_lvn": d_lvn,
                "no_poc": d_poc <= P["tol_poc"], "no_hvn": d_hvn <= P["tol_hvn"],
                "no_lvn": d_lvn <= P["tol_lvn"],
                "na_va": ref["val"] <= preco <= ref["vah"],
                "vol": vol, "delta": dl, "eficiencia": eff,
            }
            for h in HORIZONTES:
                j = i + h
                base[f"ret_{h}"] = (ticks[j]["preco"] - preco) if j < len(ticks) else None
            ctrl.append(base)

            # ── ABSORCAO
            if (no_ref and abs(dl) >= lim_delta and eff <= lim_eff
                    and vol >= lim_vol and i - ult["absorcao"] >= P["cooldown"]):
                ev["absorcao"].append(dict(base, mecanismo="absorcao",
                                           direcao=1 if dl > 0 else -1))
                ult["absorcao"] = i

            # ── EXAUSTAO
            if i >= 30 and i - ult["exaustao"] >= P["cooldown"]:
                j0, jan_a = janela(ticks, max(0, i - 30), P["janela_exa_s"])
                i0, jan_b = janela(ticks, i, P["janela_exa_s"])
                if len(jan_a) >= 10 and len(jan_b) >= 10:
                    va = sum(x["vol"] for x in jan_a)
                    vb = sum(x["vol"] for x in jan_b)
                    if va > 0 and vb > 0:
                        ea = abs(jan_a[-1]["preco"] - jan_a[0]["preco"]) / va
                        eb = abs(jan_b[-1]["preco"] - jan_b[0]["preco"]) / vb
                        mov = abs(ticks[i]["preco"] - ticks[max(0, i - 60)]["preco"])
                        if (ea > 0 and eb <= P["razao_exa"] * ea
                                and vb >= lim_vol and mov >= P["mov_min_exa"]):
                            ev["exaustao"].append(dict(base, mecanismo="exaustao",
                                                       eff_ant=ea, razao=eb / ea,
                                                       movimento=mov))
                            ult["exaustao"] = i

            # ── ROMPIMENTO
            if i >= 1 and i - ult["rompimento"] >= P["cooldown"] and abs(dl) >= lim_delta_r:
                pa = ticks[i - 1]["preco"]
                for nome, lst in (("hvn", ref["hvn"]), ("lvn", ref["lvn"])):
                    if not lst:
                        continue
                    nivel = min(lst, key=lambda x: abs(pa - x))
                    if (pa < nivel <= preco) or (pa > nivel >= preco):
                        ev["rompimento"].append(dict(base, mecanismo="rompimento",
                                                     nivel=nome, nivel_preco=nivel,
                                                     direcao=1 if preco > pa else -1))
                        ult["rompimento"] = i
                        break

            # ── REJEICAO
            if i >= 2 and i - ult["rejeicao"] >= P["cooldown"]:
                p0, p1, p2 = ticks[i - 2]["preco"], ticks[i - 1]["preco"], preco
                d0 = min(abs(p0 - ref["poc"]),
                         min([abs(p0 - x) for x in ref["hvn"]], default=1e9))
                if d0 <= P["tol_hvn"]:
                    if (p1 - p0) * (p2 - p1) < 0 and abs(p1 - p0) >= 5:
                        ev["rejeicao"].append(dict(base, mecanismo="rejeicao",
                                                   avanco=p1 - p0, retorno=p2 - p1))
                        ult["rejeicao"] = i

        for m, lst in ev.items():
            print(f"  {m:12s}: {len(lst):>6} eventos")
        print(f"  {'controle':12s}: {len(ctrl):>6} instantes")
        saida["eventos"][d] = ev
        saida["controle"][d] = ctrl

    json.dump(saida, open(SAIDA, "w"), default=str)
    print(f"\n{SAIDA}")


if __name__ == "__main__":
    main()
