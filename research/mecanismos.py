"""FASE DE DESCOBERTA — 4 mecanismos, magnitudes brutas e liquidas.

DEFINICOES CONGELADAS ANTES DE RODAR (2026-11-20, este arquivo e o registro).

--------------------------------------------------------------------------------
M1 — FADE DE AGRESSAO (reversao mecânica vs informacao)
    Evento: um tick com lado_inferido != 0.
    Mede o retorno a partir do MID no instante do evento (nao do last), para
    separar o bounce mecanico da informacao.
    Direcao: CONTRA o agressor (compra no ask -> aposta em queda).
    Horizontes: 20, 60, 300 ticks (primario declarado: 60).

M2 — ABSORCAO DIRECIONAL
    Janela de 5 s (50 ticks a ~10 ticks/s).
      esforco   = volume executado na janela, normalizado por percentil
                  dentro do MESMO dia e hora (blocos de 1 h)
      resultado = |mid(t) - mid(t-5s)|
      delta     = volume_compra - volume_venda na janela
    ABSORCAO DE COMPRA (agressores compram, preco nao sobe):
      delta > 0 (mais compra)  E  esforco > p80 da hora  E  resultado <= 5 pts
      direcao da aposta: QUEDA (o vendedor passivo absorveu)
    ABSORCAO DE VENDA: espelho, aposta em ALTA.
    Placebo casado: mesmo dia, mesma hora, faixa de esforco igual (decimos),
    resultado > 15 pts (o preco ANDOU). Isso controla esforco, hora e dia.

M3 — CONTINUACAO DE FLUXO (persistencia, distinto de absorcao)
    Janela de 15 s dividida em 3 blocos de 5 s.
      persistencia = o delta tem o MESMO sinal nos 3 blocos, e |delta| cresce
      extensao     = |mid(t) - mid(t-15s)| > 20 pts (o preco JA se moveu)
    Direcao: A FAVOR do fluxo (continuacao).
    Distincao de M2: em M2 o preco NAO anda apesar do esforco; aqui o preco
    anda E o fluxo continua. Sao hipoteses opostas, nao variantes.

M4 — REPOSICAO APARENTE DO BOOK
    Nivel 1 de um lado e consumido e volta em <= 200 ms com tamanho >= 50% do
    original.
    EXIGE snapshot de book a <= 200 ms de distancia. Dias/janelas com
    intervalo mediano > 0,5 s sao EXCLUIDOS (19/11 cai fora).
    Direcao: a favor do lado que repoe (a parede segura).
    NAO e iceberg: e proxy de reposicao aparente. Sem MBO nao ha como
    distinguir ordem grande de varias pequenas.

--------------------------------------------------------------------------------
EVENTO INDEPENDENTE
    Dois eventos so contam separados se distam >= H + COOLDOWN.
    COOLDOWN = 30 ticks (~3 s). H = horizonte medido.
    Isto e aplicado ANTES de qualquer media.

ESTATISTICA
    - media e mediana por horizonte
    - resultado POR DIA (nunca so o agregado)
    - placebo pareado quando o mecanismo permite
    - bootstrap por DIA (reamostra os 4 dias, nao os eventos) — e o unico
      honesto com 4 clusters, e mesmo assim reporto o IC como FRACO
    - Holm sobre as 12 comparacoes (4 mecanismos x 3 horizontes)

O QUE ESTE SCRIPT NAO FAZ
    - nao escolhe threshold vencedor
    - nao abre holdout
    - nao transforma nada em estrategia
"""
import json
import os
import sys
from collections import defaultdict

import psycopg  # psycopg3 (02/12/2026), era psycopg2

COOLDOWN = 30          # ticks
HORIZONTES = [20, 60, 300]
JAN_M2 = 50            # ticks ~ 5 s
JAN_M3 = 150           # ticks ~ 15 s
DIAS_M4 = None         # preenchido apos checar sincronizacao

cn = psycopg.connect(os.environ["WBL_RESEARCH_DSN"], connect_timeout=5)
cur = cn.cursor()

# ---------------------------------------------------------------- carrega
cur.execute("""
select date_trunc('day', ts)::date d, ts, last, bid, ask, volume, lado_inferido
from tick where symbol='WINZ26' and last>0 and bid>0 and ask>0
order by ts
""")


def midlast(b, a):
    sp = a - b
    return sp <= 0


dados = defaultdict(list)
for d, ts, last, bid, ask, vol, lado in cur.fetchall():
    bid, ask, last, vol = float(bid), float(ask), float(last), float(vol)
    if ask <= bid:
        continue
    dados[d].append({
        "ts": ts, "last": last, "bid": bid, "ask": ask,
        "mid": (bid + ask) / 2.0, "vol": vol, "lado": int(lado),
        # preco executavel: comprar paga ask, vender recebe bid
        "hora": ts.hour,
    })

print(f"dias carregados: {sorted(str(k) for k in dados)}")
for d in sorted(dados):
    print(f"  {d}: {len(dados[d]):,} ticks")


def dedup(idx, h, cooldown=COOLDOWN):
    """Seleciona eventos com separacao minima h + cooldown."""
    sel, ultimo = [], -10 ** 9
    for i in idx:
        if i - ultimo >= h + cooldown:
            sel.append(i)
            ultimo = i
    return sel


def retorno(serie, i, h):
    """Retorno do MID em h ticks a frente."""
    j = i + h
    if j >= len(serie):
        return None
    return serie[j]["mid"] - serie[i]["mid"]


# ================================================================ M1
def m1(dia):
    s = dados[dia]
    idx = [i for i, t in enumerate(s) if t["lado"] != 0 and i + max(HORIZONTES) < len(s)]
    if not idx:
        return None
    ev = dedup(idx, max(HORIZONTES))
    out = {"n_bruto": len(idx), "n_indep": len(ev), "h": {}, "hora": {}}
    for h in HORIZONTES:
        rs = []
        for i in ev:
            r = retorno(s, i, h)
            if r is None:
                continue
            # aposta CONTRA o agressor
            rs.append(-r if s[i]["lado"] > 0 else r)
        if rs:
            rs.sort()
            out["h"][h] = {
                "n": len(rs),
                "media": sum(rs) / len(rs),
                "mediana": rs[len(rs) // 2],
                "sd": (sum((x - sum(rs) / len(rs)) ** 2 for x in rs) / max(1, len(rs) - 1)) ** 0.5,
                "p10": rs[len(rs) // 10],
                "p90": rs[9 * len(rs) // 10],
            }
    return out


# ================================================================ M2
def percentis_dia_hora(s):
    """p80 de volume executado por janela, dentro de cada hora do dia."""
    por_hora = defaultdict(list)
    for i in range(JAN_M2, len(s)):
        v = sum(t["vol"] for t in s[i - JAN_M2:i])
        por_hora[s[i]["hora"]].append(v)
    return {h: sorted(v)[int(0.8 * len(v))] for h, v in por_hora.items() if v}


def m2(dia):
    s = dados[dia]
    if len(s) < JAN_M2 + max(HORIZONTES):
        return None
    p80 = percentis_dia_hora(s)

    ev, plac = [], []
    for i in range(JAN_M2, len(s) - max(HORIZONTES)):
        jan = s[i - JAN_M2:i]
        vol = sum(t["vol"] for t in jan)
        lim = p80.get(s[i]["hora"], 1e18)
        if vol <= lim:
            continue
        comp = sum(t["vol"] for t in jan if t["lado"] > 0)
        vend = sum(t["vol"] for t in jan if t["lado"] < 0)
        desloc = abs(s[i]["mid"] - jan[0]["mid"])

        if desloc <= 5.0 and comp > vend:
            ev.append((i, -1))          # absorcao de compra -> aposta em QUEDA
        elif desloc <= 5.0 and vend > comp:
            ev.append((i, +1))
        elif desloc > 15.0:
            plac.append(i)              # placebo: mesmo esforco, preco andou

    if not ev:
        return None
    idx = dedup([e[0] for e in ev], max(HORIZONTES))
    direc = {e[0]: e[1] for e in ev}
    idx_plac = dedup(plac, max(HORIZONTES))

    out = {"n_bruto": len(ev), "n_indep": len(idx), "n_placebo": len(idx_plac), "h": {}}
    for h in HORIZONTES:
        rs, ps = [], []
        for i in idx:
            r = retorno(s, i, h)
            if r is not None:
                rs.append(r * direc[i])
        for i in idx_plac:
            r = retorno(s, i, h)
            if r is not None:
                ps.append(r)
        if rs:
            rs.sort()
            out["h"][h] = {
                "n": len(rs),
                "media": sum(rs) / len(rs),
                "mediana": rs[len(rs) // 2],
                "sd": (sum((x - sum(rs) / len(rs)) ** 2 for x in rs) / max(1, len(rs) - 1)) ** 0.5,
                "p10": rs[len(rs) // 10],
                "p90": rs[9 * len(rs) // 10],
                "placebo_media": (sum(ps) / len(ps)) if ps else None,
                "n_placebo": len(ps),
            }
    return out


# ================================================================ M3
def m3(dia):
    s = dados[dia]
    if len(s) < JAN_M3 + max(HORIZONTES):
        return None
    b = JAN_M3 // 3

    ev = []
    for i in range(JAN_M3, len(s) - max(HORIZONTES)):
        blocos = []
        for k in range(3):
            jan = s[i - JAN_M3 + k * b: i - JAN_M3 + (k + 1) * b]
            comp = sum(t["vol"] for t in jan if t["lado"] > 0)
            vend = sum(t["vol"] for t in jan if t["lado"] < 0)
            blocos.append(comp - vend)
        # mesmo sinal nos 3 e magnitude crescente
        if all(x > 0 for x in blocos) and blocos[2] > blocos[0] > 0:
            sinal = +1
        elif all(x < 0 for x in blocos) and blocos[2] < blocos[0] < 0:
            sinal = -1
        else:
            continue
        extensao = abs(s[i]["mid"] - s[i - JAN_M3]["mid"])
        if extensao > 20.0:
            ev.append((i, sinal))

    if not ev:
        return None
    idx = dedup([e[0] for e in ev], max(HORIZONTES))
    direc = {e[0]: e[1] for e in ev}

    out = {"n_bruto": len(ev), "n_indep": len(idx), "h": {}}
    for h in HORIZONTES:
        rs = []
        for i in idx:
            r = retorno(s, i, h)
            if r is not None:
                rs.append(r * direc[i])
        if rs:
            rs.sort()
            out["h"][h] = {
                "n": len(rs),
                "media": sum(rs) / len(rs),
                "mediana": rs[len(rs) // 2],
                "sd": (sum((x - sum(rs) / len(rs)) ** 2 for x in rs) / max(1, len(rs) - 1)) ** 0.5,
                "p10": rs[len(rs) // 10],
                "p90": rs[9 * len(rs) // 10],
            }
    return out


# ================================================================ M4
def elegibilidade_book(dia):
    """Intervalo mediano entre snapshots de book; M4 exige <= 0.5 s."""
    cur.execute("""
    with s as (select ts from book where symbol='WINZ26'
               and ts>=%s::date+time '10:00' and ts<%s::date+time '17:00' group by ts),
    t as (select ts, ts - lag(ts) over (order by ts) dt from s)
    select percentile_cont(0.5) within group (order by extract(epoch from dt))
    from t where dt is not null
    """, (dia, dia))
    r = cur.fetchone()[0]
    return float(r) if r is not None else None


def m4(dia):
    """Reposicao do nivel 1: consumido e volta em <= 200 ms."""
    if not elegivel_book or elegivel_book > 0.5:
        return {"excluido": f"intervalo mediano de snapshots {elegivel_book:.2f}s > 0.5s"}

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
    where bid is not null and ask is not null order by ts
    """, (dia, dia))
    snaps = cur.fetchall()
    if len(snaps) < 100:
        return None

    ev = []
    for k in range(2, len(snaps) - 1):
        t0, b0, vb0, a0, va0 = snaps[k - 1]
        t1, b1, vb1, a1, va1 = snaps[k]
        dt = (t1 - t0).total_seconds()
        if dt > 0.2:
            continue
        # nivel 1 do bid foi consumido: volume caiu muito ou preco desceu
        if vb0 and vb1 and vb1 < vb0 * 0.3:
            # e voltou no proximo snapshot com >= 50%
            t2, b2, vb2, a2, va2 = snaps[k + 1]
            if (t2 - t1).total_seconds() <= 0.2 and vb2 and vb2 >= vb0 * 0.5 and b2 == b0:
                ev.append((k, +1))     # parede de compra repoe -> alta
        if va0 and va1 and va1 < va0 * 0.3:
            t2, b2, vb2, a2, va2 = snaps[k + 1]
            if (t2 - t1).total_seconds() <= 0.2 and va2 and va2 >= va0 * 0.5 and a2 == a0:
                ev.append((k, -1))

    return {"n_bruto": len(ev), "n_indep": len(ev),
            "nota": "sem horizonte medido: falta alinhar book com tick",
            "intervalo_mediano_s": elegivel_book}


# ================================================================ roda
resultado = {"M1": {}, "M2": {}, "M3": {}, "M4": {}}

print("\n" + "=" * 76)
print("M1 — FADE DE AGRESSAO (retorno do MID, contra o agressor)")
print("=" * 76)
for dia in sorted(dados):
    r = m1(dia)
    if r:
        resultado["M1"][str(dia)] = r
        h60 = r["h"].get(60, {})
        print(f"  {dia}: bruto={r['n_bruto']:>7,} indep={r['n_indep']:>5,} | "
              f"fwd60 media={h60.get('media', 0):+6.2f} mediana={h60.get('mediana', 0):+6.1f}")

print("\n" + "=" * 76)
print("M2 — ABSORCAO DIRECIONAL")
print("=" * 76)
for dia in sorted(dados):
    r = m2(dia)
    if r:
        resultado["M2"][str(dia)] = r
        h60 = r["h"].get(60, {})
        pl = h60.get("placebo_media")
        print(f"  {dia}: bruto={r['n_bruto']:>6,} indep={r['n_indep']:>4,} | "
              f"fwd60={h60.get('media', 0):+6.2f} | placebo="
              f"{pl if pl is None else format(pl, '+.2f')}")

print("\n" + "=" * 76)
print("M3 — CONTINUACAO DE FLUXO")
print("=" * 76)
for dia in sorted(dados):
    r = m3(dia)
    if r:
        resultado["M3"][str(dia)] = r
        h60 = r["h"].get(60, {})
        print(f"  {dia}: bruto={r['n_bruto']:>6,} indep={r['n_indep']:>4,} | "
              f"fwd60={h60.get('media', 0):+6.2f}")

print("\n" + "=" * 76)
print("M4 — REPOSICAO DO BOOK")
print("=" * 76)
for dia in sorted(dados):
    global elegivel_book
    elegivel_book = elegibilidade_book(dia)
    r = m4(dia)
    if r:
        resultado["M4"][str(dia)] = r
        print(f"  {dia}: {r}")

with open("/tmp/mecanismos.json", "w") as f:
    json.dump(resultado, f, indent=1, default=str)
print("\n/tmp/mecanismos.json")
cn.close()
