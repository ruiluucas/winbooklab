"""ETAPA 2 — Volume at Price (Volume Profile) do WIN, sem distribuicao artificial.

PRINCIPIO
    Cada negocio tem preco e volume. Volume inteiro vai para o preco onde ocorreu.
    Nenhum volume e rateado entre niveis. Nenhuma interpolacao.

FONTE ...... wbl-db / tick, symbol WINZ26, filtro preco %% 5 = 0
JANELA ..... 2026-11-16 .. 2026-11-19
GERADO ..... 20/11/2026

REGRA ANTI-LOOK-AHEAD (obrigatoria)
    - `perfil_estatico(dia D)` = perfil completo de D. Pode ser usado para
      formar zonas que valem para D+1. NUNCA para D.
    - `developing(dia D, t)` = perfil acumulado usando SOMENTE ticks com ts <= t.
    Toda avaliacao intraday usa `developing`, jamais o estatico do proprio dia.

USO
    WBL_RESEARCH_DSN="postgresql://..." .venv/bin/python research/etapa2_volume_profile.py
"""
import json
import os
import sys
from collections import defaultdict

import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18", "2026-11-19")
TICK = 5.0
SAIDA = "/tmp/volume_profile.json"

# Dias declarados INELEGIVEIS na Etapa 1, com motivo. Nao entram no perfil.
INELEGIVEIS = {
    "2026-11-19": "book corrompido (ask niveis 5-9, bid 0-4) + 74% dos ticks "
                  "after-market; so 0,36 h de bloco valido no pregao",
}


# ───────────────────────────────────────────────────────────── carregamento
def carrega():
    cn = psycopg.connect(DSN, connect_timeout=5)
    cur = cn.cursor()
    cur.execute(f"""
      select (ts at time zone '{TZ}')::date d, ts, last, volume, lado_inferido
      from tick
      where symbol = %s
        and volume > 0
        and last > 0
        and (last::bigint %% 5) = 0          -- grade real do WIN
      order by ts""", (SYM,))
    por_dia = defaultdict(list)
    for d, ts, preco, vol, lado in cur.fetchall():
        por_dia[str(d)].append((ts, float(preco), float(vol), int(lado)))
    cn.close()
    return por_dia


# ───────────────────────────────────────────────────────────── perfil
def perfil(ticks):
    """Volume at price a partir de negocios. Sem rateio.

    Retorna dict com: vol_por_preco, compra, venda, delta, total.
    """
    vol = defaultdict(float)
    compra = defaultdict(float)
    venda = defaultdict(float)
    sem_lado = defaultdict(float)
    for _ts, preco, v, lado in ticks:
        vol[preco] += v
        if lado > 0:
            compra[preco] += v
        elif lado < 0:
            venda[preco] += v
        else:
            sem_lado[preco] += v
    delta = {p: compra.get(p, 0.0) - venda.get(p, 0.0) for p in vol}
    return {
        "vol_por_preco": dict(vol),
        "compra": dict(compra),
        "venda": dict(venda),
        "sem_lado": dict(sem_lado),
        "delta": delta,
        "total": sum(vol.values()),
        "n_trades": len(ticks),
    }


def perfil_developing(ticks, ate_ts):
    """Perfil acumulado usando SOMENTE ticks com ts <= ate_ts."""
    return perfil([t for t in ticks if t[0] <= ate_ts])


# ───────────────────────────────────────────────────────────── zonas
def zonas(p, pct_valor=70.0):
    """Value Area pelo metodo classico (expansao a partir do POC).

    POC  = preco de maior volume negociado.
    VAH  = limite superior da Value Area.
    VAL  = limite inferior.
    HVN  = pico local com volume >= 2.0x a media por preco, com vizinhanca
           de +-3 precos (15 pontos) monotonica em direcao ao pico.
    LVN  = vale local com volume <= 0.4x a media, mesma vizinhanca.

    POR QUE O CRITERIO E ESTREITO
    Com 600+ precos tocados, a media por preco e baixa e qualquer ruido
    passa de 1.5x. HVN util e aquele que forma uma REGIAO, nao um pico de
    um unico preco. Por isso exijo vizinhanca de +-3 sem quebra de monotonia.
    """
    vol = p["vol_por_preco"]
    if not vol:
        return None
    precos = sorted(vol)
    total = sum(vol.values())
    poc = max(vol, key=lambda k: vol[k])

    meta = total * pct_valor / 100.0
    acum = vol[poc]
    lo = hi = precos.index(poc)

    while acum < meta and (lo > 0 or hi < len(precos) - 1):
        v_baixo = vol[precos[lo - 1]] if lo > 0 else -1
        v_cima = vol[precos[hi + 1]] if hi < len(precos) - 1 else -1
        if v_cima >= v_baixo and hi < len(precos) - 1:
            hi += 1
            acum += vol[precos[hi]]
        elif lo > 0:
            lo -= 1
            acum += vol[precos[lo]]
        else:
            break

    val, vah = precos[lo], precos[hi]

    # HVN / LVN com vizinhanca de +-3 e monotonia em direcao ao pico
    media = total / len(precos)
    hvn, lvn = [], []
    for i in range(3, len(precos) - 3):
        v = vol[precos[i]]
        esq = [vol[precos[i - k]] for k in (1, 2, 3)]
        dir_ = [vol[precos[i + k]] for k in (1, 2, 3)]
        # HVN: pico E vizinhanca decrescente dos dois lados
        if v >= 2.0 * media and all(v > x for x in esq) and all(v > x for x in dir_):
            estrito = (esq[0] > esq[1] > esq[2]) and (dir_[0] > dir_[1] > dir_[2])
            if estrito or v >= 3.0 * media:
                hvn.append(precos[i])
        # LVN: vale E vizinhanca crescente dos dois lados
        if v <= 0.4 * media and all(v < x for x in esq) and all(v < x for x in dir_):
            estrito = (esq[0] < esq[1] < esq[2]) and (dir_[0] < dir_[1] < dir_[2])
            if estrito or v <= 0.2 * media:
                lvn.append(precos[i])

    return {
        "poc": poc, "vah": vah, "val": val,
        "cobertura_va_pct": 100.0 * acum / total,
        "n_precos": len(precos),
        "preco_min": precos[0], "preco_max": precos[-1],
        "hvn": sorted(hvn), "lvn": sorted(lvn),
        "media_vol_por_preco": media,
    }


def main():
    por_dia = carrega()
    saida = {}

    print("=" * 78)
    print("VOLUME AT PRICE — WIN, sem distribuicao artificial")
    print("=" * 78)

    for d in DIAS:
        ticks = por_dia.get(d, [])
        if d in INELEGIVEIS:
            print(f"\n{'─' * 74}\n{d} — INELEGIVEL\n{'─' * 74}")
            print(f"  {INELEGIVEIS[d]}")
            saida[d] = {"inelegivel": INELEGIVEIS[d]}
            continue
        if not ticks:
            print(f"\n{d}: SEM DADO")
            continue
        p = perfil(ticks)
        z = zonas(p)

        comp = sum(p["compra"].values())
        vend = sum(p["venda"].values())
        sem = sum(p["sem_lado"].values())

        print(f"\n{'─' * 74}")
        print(f"{d}")
        print(f"{'─' * 74}")
        print(f"  negocios........ {p['n_trades']:,}")
        print(f"  volume total.... {p['total']:,.0f} contratos")
        print(f"  compra.......... {comp:,.0f}  ({100*comp/p['total']:.1f}%)")
        print(f"  venda........... {vend:,.0f}  ({100*vend/p['total']:.1f}%)")
        print(f"  sem lado........ {sem:,.0f}  ({100*sem/p['total']:.1f}%)")
        print(f"  delta total..... {comp-vend:+,.0f}")
        print(f"  precos tocados.. {z['n_precos']}  ({z['preco_min']:.0f} .. {z['preco_max']:.0f})")
        print(f"  POC............. {z['poc']:.0f}")
        print(f"  VAH............. {z['vah']:.0f}")
        print(f"  VAL............. {z['val']:.0f}")
        print(f"  Value Area...... {z['cobertura_va_pct']:.1f}% do volume em {int((z['vah']-z['val'])/TICK)+1} precos")
        print(f"  HVN............ {', '.join(f'{x:.0f}' for x in z['hvn']) or '—'}")
        print(f"  LVN............ {', '.join(f'{x:.0f}' for x in z['lvn']) or '—'}")

        # delta por preco: onde esta o desequilibrio
        dpos = sorted(p["delta"].items(), key=lambda kv: -kv[1])[:3]
        dneg = sorted(p["delta"].items(), key=lambda kv: kv[1])[:3]
        print(f"  top delta +.... " + " · ".join(f"{int(k)}:{v:+.0f}" for k, v in dpos))
        print(f"  top delta -.... " + " · ".join(f"{int(k)}:{v:+.0f}" for k, v in dneg))

        # concentracao: quanto do volume nos 3 precos mais negociados
        top3 = sorted(p["vol_por_preco"].values(), reverse=True)[:3]
        print(f"  concentracao... top3 precos = {100*sum(top3)/p['total']:.1f}% do volume")

        saida[d] = {
            "n_trades": p["n_trades"], "volume": p["total"],
            "compra": comp, "venda": vend, "sem_lado": sem, "delta_total": comp - vend,
            "zonas": z,
            "vol_por_preco": {str(int(k)): v for k, v in sorted(p["vol_por_preco"].items())},
            "delta_por_preco": {str(int(k)): v for k, v in sorted(p["delta"].items())},
        }

    # ─────── transferencia: perfil de D aplicado ao dia seguinte
    print("\n" + "=" * 78)
    print("PERFIL CONGELADO x DIA SEGUINTE — as zonas de ontem contem o preco de hoje?")
    print("=" * 78)
    print(f"  {'perfil de':12s} {'aplicado a':12s} {'POC':>7s} {'VAH':>7s} {'VAL':>7s} "
          f"{'% tempo na VA':>14s} {'abriu na VA?':>13s}")
    for i in range(len(DIAS) - 1):
        d0, d1 = DIAS[i], DIAS[i + 1]
        if d0 not in saida or "zonas" not in saida[d0]:
            print(f"  {d0:12s} {d1:12s}  — perfil de origem inelegivel, pulado")
            continue
        if not por_dia.get(d1) or d1 in INELEGIVEIS:
            continue
        z = saida[d0]["zonas"]
        t1 = por_dia[d1]
        na_va = sum(1 for _ts, pr, _v, _l in t1 if z["val"] <= pr <= z["vah"])
        abre = t1[0][1]
        print(f"  {d0:12s} {d1:12s} {z['poc']:>7.0f} {z['vah']:>7.0f} {z['val']:>7.0f} "
              f"{100*na_va/len(t1):>13.1f}% {('sim' if z['val'] <= abre <= z['vah'] else 'NAO'):>13s}")

    # ─────── developing: o perfil muda de opinião durante o dia?
    print("\n" + "=" * 78)
    print("DEVELOPING PROFILE — POC/VAH/VAL a cada hora (so dado ate aquele instante)")
    print("=" * 78)
    for d in DIAS:
        ticks = por_dia.get(d, [])
        if not ticks or d in INELEGIVEIS:
            continue
        print(f"\n  {d}")
        print(f"    {'hora':>5s} {'POC':>7s} {'VAH':>7s} {'VAL':>7s} {'vol acum':>11s} {'preco':>7s} {'POC dentro?':>12s}")
        marcas = sorted({t[0].replace(minute=0, second=0, microsecond=0) for t in ticks})
        for h in marcas[::2]:
            pd_ = perfil_developing(ticks, h + __import__("datetime").timedelta(hours=1))
            z = zonas(pd_)
            if not z:
                continue
            preco_atual = [t for t in ticks if t[0] <= h + __import__("datetime").timedelta(hours=1)][-1][1]
            dentro = "sim" if z["val"] <= preco_atual <= z["vah"] else "NAO"
            print(f"    {h:%H:00} {z['poc']:>7.0f} {z['vah']:>7.0f} {z['val']:>7.0f} "
                  f"{pd_['total']:>11,.0f} {preco_atual:>7.0f} {dentro:>12s}")

    json.dump(saida, open(SAIDA, "w"), indent=1, default=str)
    print(f"\n{SAIDA}")


if __name__ == "__main__":
    main()
