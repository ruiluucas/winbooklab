"""ETAPA 3 — Motor de eventos: absorcao, exaustao, rompimento, rejeicao.

DESENHO
    Quatro mecanismos, cada um com INSTANTE DE OBSERVACAO declarado.
    Nenhuma feature usa dado posterior a `t_obs`. Retorno futuro e medido
    SO DEPOIS de t_obs, e nunca alimenta a classificacao.

    Referencias (aprovadas 20/11): POC e HVN como principais, LVN para
    deslocamento acelerado, VAH/VAL apenas como contexto.

    Referencias HISTORICAS: perfil de D-1 congelado. Nunca o perfil do
    proprio dia (isso seria look-ahead).

ANOMALIA EXCLUIDA
    Janela 18/11 14:45:00-14:46:15 com resolucao 0,5 pt e descartada.

FONTE ... wbl-db, tick + book + book_delta_v2, WINZ26
JANELA .. 16, 17, 18/11/2026
SAIDA ... /tmp/etapa3_eventos.json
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
SAIDA = "/tmp/etapa3_eventos.json"

# janela contaminada por resolucao 0,5 pt
BAD_INI = "2026-11-18 14:45:00-03"
BAD_FIM = "2026-11-18 14:46:15-03"

HORIZONTES = (20, 60, 300)     # ticks
PREGAO = (10, 17)

# ─────────────────────────────────────────── parametros DECLARADOS antes de ver retorno
# NAO sao "vencedores" — sao os unicos valores que vou rodar nesta fase.
P = {
    "janela_fluxo_s": 3.0,      # janela para medir agressao no evento
    "janela_exaustao_s": 15.0,  # janela para medir perda de eficiencia
    "tol_hvn_pts": 10.0,        # distancia para "estar no HVN" (2 ticks)
    "tol_poc_pts": 5.0,         # distancia para "estar no POC" (1 tick)
    "tol_lvn_pts": 10.0,
    "cooldown_ticks": 60,       # separacao minima entre eventos independentes
    "vol_min_contratos": 5,     # piso para considerar fluxo relevante
}


def conecta():
    return psycopg.connect(DSN, connect_timeout=5)


# ═══════════════════════════════════════════════════════════ carga
def carrega_ticks():
    cn = conecta()
    cur = cn.cursor()
    cur.execute(f"""
      select (ts at time zone '{TZ}')::date d, ts, last, volume, lado_inferido, bid, ask
      from tick
      where symbol=%s and volume>0 and last>0
        and (last::bigint %% 5)=0
        and not (ts between %s and %s)
        and (ts at time zone '{TZ}')::date = any(%s::date[])
      order by ts""", (SYM, BAD_INI, BAD_FIM, list(DIAS)))
    por_dia = defaultdict(list)
    for d, ts, preco, vol, lado, bid, ask in cur.fetchall():
        por_dia[str(d)].append({
            "ts": ts, "preco": float(preco), "vol": float(vol),
            "lado": int(lado), "bid": float(bid), "ask": float(ask),
        })
    cn.close()
    return por_dia


def carrega_book_topo():
    """Topo do book por snapshot, para profundidade e alteracao de liquidez."""
    cn = conecta()
    cur = cn.cursor()
    cur.execute(f"""
      select (ts at time zone '{TZ}')::date d, ts,
        max(volume) filter (where lado=2 and nivel=0) vbid,
        max(volume) filter (where lado=1 and nivel=0) vask,
        max(preco)  filter (where lado=2 and nivel=0) pbid,
        min(preco)  filter (where lado=1 and nivel=0) pask
      from book
      where symbol=%s 
        and not (ts between %s and %s)
        and (ts at time zone '{TZ}')::date = any(%s::date[])
      group by 1,2 order by ts""", (SYM, BAD_INI, BAD_FIM, list(DIAS)))
    por_dia = defaultdict(list)
    for d, ts, vb, va, pb, pa in cur.fetchall():
        if vb is None or va is None:
            continue
        por_dia[str(d)].append({
            "ts": ts, "vbid": float(vb), "vask": float(va),
            "pbid": float(pb), "pask": float(pa),
        })
    cn.close()
    return por_dia


# ═══════════════════════════════════════════════════════════ referencias
def perfil_dia(ticks):
    vol = defaultdict(float)
    comp = defaultdict(float)
    vend = defaultdict(float)
    for t in ticks:
        vol[t["preco"]] += t["vol"]
        if t["lado"] > 0:
            comp[t["preco"]] += t["vol"]
        elif t["lado"] < 0:
            vend[t["preco"]] += t["vol"]
    return vol, comp, vend


def zonas_ref(vol):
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
        if v >= 2.0 * media and all(v > x for x in esq) and all(v > x for x in dir_):
            if ((esq[0] > esq[1] > esq[2]) and (dir_[0] > dir_[1] > dir_[2])) or v >= 3.0 * media:
                hvn.append(precos[i])
        if v <= 0.4 * media and all(v < x for x in esq) and all(v < x for x in dir_):
            if ((esq[0] < esq[1] < esq[2]) and (dir_[0] < dir_[1] < dir_[2])) or v <= 0.2 * media:
                lvn.append(precos[i])

    return {"poc": poc, "vah": precos[hi], "val": precos[lo],
            "hvn": sorted(hvn), "lvn": sorted(lvn)}


# ═══════════════════════════════════════════════════════════ indicadores
def eficiencia(ticks, i, janela_s):
    """Deslocamento absoluto por unidade de volume na janela ANTES de i.

    Esta e a medida de 'quanto o preco anda por contrato'. Absorcao =
    volume alto com eficiencia baixa. Exaustao = eficiencia caindo.
    """
    if i <= 0:
        return None, None, None
    t0 = ticks[i]["ts"] - timedelta(seconds=janela_s)
    j = i
    while j > 0 and ticks[j]["ts"] >= t0:
        j -= 1
    jan = ticks[j:i]
    if len(jan) < 3:
        return None, None, None
    vol = sum(x["vol"] for x in jan)
    desloc = abs(ticks[i]["preco"] - jan[0]["preco"])
    delta = sum(x["vol"] if x["lado"] > 0 else -x["vol"] if x["lado"] < 0 else 0 for x in jan)
    return (desloc / vol if vol else None), vol, delta


def retorno(ticks, i, h):
    j = i + h
    if j >= len(ticks):
        return None
    return ticks[j]["preco"] - ticks[i]["preco"]


def referee(preco, ref):
    """Classifica a posicao do preco em relacao as referencias."""
    if ref is None:
        return None
    d_poc = abs(preco - ref["poc"])
    d_hvn = min([abs(preco - h) for h in ref["hvn"]], default=1e9)
    d_lvn = min([abs(preco - l) for l in ref["lvn"]], default=1e9)
    return {
        "d_poc_pts": preco - ref["poc"],
        "dist_poc": d_poc,
        "dist_hvn": d_hvn,
        "dist_lvn": d_lvn,
        "no_poc": d_poc <= P["tol_poc_pts"],
        "no_hvn": d_hvn <= P["tol_hvn_pts"],
        "no_lvn": d_lvn <= P["tol_lvn_pts"],
        "na_va": ref["val"] <= preco <= ref["vah"],
    }


def main():
    print("=" * 78)
    print("ETAPA 3 — MOTOR DE EVENTOS")
    print("=" * 78)
    print("\nparametros declarados ANTES de ver qualquer retorno:")
    for k, v in P.items():
        print(f"  {k:22s} = {v}")

    ticks_d = carrega_ticks()
    book_d = carrega_book_topo()

    print("\ncarga:")
    for d in DIAS:
        print(f"  {d}: {len(ticks_d.get(d, [])):>7,} ticks  {len(book_d.get(d, [])):>7,} snapshots")

    # referencias historicas: perfil de D-1
    perfis = {}
    for d in DIAS:
        vol, comp, vend = perfil_dia(ticks_d.get(d, []))
        perfis[d] = {"vol": dict(vol), "comp": dict(comp), "vend": dict(vend),
                     "zonas": zonas_ref(vol)}

    print("\nreferencias historicas (perfil congelado):")
    for d in DIAS:
        z = perfis[d]["zonas"]
        if z:
            print(f"  {d}: POC={z['poc']:.0f} HVN={len(z['hvn'])} LVN={len(z['lvn'])} "
                  f"VA={z['val']:.0f}..{z['vah']:.0f}")

    # Dia i usa referencia de i-1. Dia 1 (16/11) nao tem referencia -> excluido.
    eventos = {m: [] for m in ("absorcao", "exaustao", "rompimento", "rejeicao")}
    controle_todos = []

    for k in range(1, len(DIAS)):
        d = DIAS[k]
        dref = DIAS[k - 1]
        ref = perfis[dref]["zonas"]
        if ref is None or not ticks_d.get(d):
            continue
        ticks = ticks_d[d]
        books = book_d.get(d, [])

        # indice do book mais recente <= ts (sem look-ahead)
        bi, b = 0, None

        for i in range(1, len(ticks)):
            t = ticks[i]
            ts = t["ts"]
            hora = ts.hour
            if not (PREGAO[0] <= hora < PREGAO[1]):
                continue
            while bi < len(books) and books[bi]["ts"] <= ts:
                b = books[bi]
                bi += 1

            r = referee(t["preco"], ref)
            if r is None:
                continue

            n = k
            if i + max(HORIZONTES) >= len(ticks):
                continue

            eff, vol_jan, delta_jan = eficiencia(ticks, i, P["janela_fluxo_s"])
            if eff is None or vol_jan < P["vol_min_contratos"]:
                continue

            # volatilidade anterior: amplitude na janela
            j0 = max(0, i - 100)
            jan_ant = ticks[j0:i]
            amp_ant = (max(x["preco"] for x in jan_ant) - min(x["preco"] for x in jan_ant)) if jan_ant else None

            base = {
                "dia": d, "i": i, "ts": ts.isoformat(),
                "preco": t["preco"],
                "dist_poc": r["dist_poc"], "dist_hvn": r["dist_hvn"],
                "dist_lvn": r["dist_lvn"],
                "no_poc": r["no_poc"], "no_hvn": r["no_hvn"], "no_lvn": r["no_lvn"],
                "na_va": r["na_va"],
                "vol_janela": vol_jan, "delta_janela": delta_jan,
                "eficiencia": eff,
                "amplitude_ant": amp_ant,
                "vbid": b["vbid"] if b else None,
                "vask": b["vask"] if b else None,
                "spread": (b["pask"] - b["pbid"]) if b else None,
            }
            for h in HORIZONTES:
                base[f"ret_{h}"] = retorno(ticks, i, h)

            # ── MECANISMO 1: ABSORCAO
            # Definicao: preco EM referencia (poc/hvn), agressao DIRECIONAL
            # forte (|delta| alto) mas eficiencia BAIXA (preco nao anda).
            # t_obs = i (o proprio tick). Volume/delta da janela que TERMINA em i.
            if (r["no_poc"] or r["no_hvn"]) and abs(delta_jan) >= 3 * vol_jan * 0.3:
                if eff < 0.5:  # menos de 0,5 pt por contrato
                    ev = dict(base, mecanismo="absorcao",
                              direcao_agressao=1 if delta_jan > 0 else -1,
                              t_obs=ts.isoformat())
                    eventos["absorcao"].append(ev)

            # ── MECANISMO 2: EXAUSTAO
            # Definicao: eficiencia da janela atual MENOR que a da janela
            # anterior, com volume ainda alto. t_obs = i.
            e_ant, v_ant, d_ant = eficiencia(ticks, i - 30, P["janela_exaustao_s"])
            if e_ant is not None and e_ant > 0:
                if eff < 0.5 * e_ant and vol_jan >= P["vol_min_contratos"]:
                    ev = dict(base, mecanismo="exaustao",
                              eficiencia_ant=e_ant, razao_eficiencia=eff / e_ant,
                              t_obs=ts.isoformat())
                    eventos["exaustao"].append(ev)

            # ── MECANISMO 3: ROMPIMENTO
            # Definicao: preco ATRAVESSA referencia (estava de um lado,
            # agora do outro) com fluxo na direcao do rompimento.
            if i >= 1:
                p_ant = ticks[i - 1]["preco"]
                for nome, nivel in (("hvn", min(ref["hvn"], key=lambda x: abs(p_ant - x)) if ref["hvn"] else None),
                                    ("lvn", min(ref["lvn"], key=lambda x: abs(p_ant - x)) if ref["lvn"] else None)):
                    if nivel is None:
                        continue
                    cruzou = (p_ant < nivel <= t["preco"]) or (p_ant > nivel >= t["preco"])
                    if cruzou and abs(delta_jan) >= P["vol_min_contratos"]:
                        ev = dict(base, mecanismo="rompimento", nivel=nome,
                                  nivel_preco=nivel,
                                  direcao=1 if t["preco"] > p_ant else -1,
                                  t_obs=ts.isoformat())
                        eventos["rompimento"].append(ev)

            # ── MECANISMO 4: REJEICAO
            # Definicao: preco TOCA a referencia, avanca contra ela e volta
            # no tick seguinte. t_obs = tick do retorno.
            if i >= 2:
                p1, p2 = ticks[i - 2]["preco"], ticks[i - 1]["preco"]
                for nome, d_ in (("poc", abs(p1 - ref["poc"])),
                                 ("hvn", min([abs(p1 - h) for h in ref["hvn"]], default=1e9))):
                    if d_ <= P["tol_hvn_pts"]:
                        # tocou, avancou para dentro, voltou
                        if (p2 - p1) * (t["preco"] - p2) < 0:
                            ev = dict(base, mecanismo="rejeicao", nivel=nome,
                                      t_obs=ts.isoformat())
                            eventos["rejeicao"].append(ev)

            controle_todos.append(base)

    print("\n" + "=" * 78)
    print("FREQUENCIA DE EVENTOS")
    print("=" * 78)
    for m, evs in eventos.items():
        por_dia = defaultdict(int)
        for e in evs:
            por_dia[e["dia"]] += 1
        print(f"\n  {m.upper()}: {len(evs)} eventos")
        for d in DIAS:
            if por_dia[d]:
                print(f"    {d}: {por_dia[d]:>6}")

    print(f"\n  base de controle (todos os instantes validos): {len(controle_todos):,}")
    for d in DIAS:
        n = sum(1 for c in controle_todos if c["dia"] == d)
        if n:
            print(f"    {d}: {n:>7,}")

    json.dump({"eventos": eventos, "controle": controle_todos, "params": P},
              open(SAIDA, "w"), default=str, indent=1)
    print(f"\n{SAIDA}")


if __name__ == "__main__":
    main()
