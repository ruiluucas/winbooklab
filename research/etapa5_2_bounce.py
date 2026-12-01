"""ETAPA 5.2 — O efeito e bid-ask bounce? Teste definitivo.

HIPOTESE
    O last do negocio carrega o proprio lado da agressao:
      compra -> ocorre no ASK (preco alto)
      venda  -> ocorre no BID (preco baixo)
    Ai "delta positivo -> retorno negativo" e MECANICO: o ponto de partida
    estava artificialmente alto (ask) e o preco volta ao meio.

TESTES
    T1  retorno medido no mid           -> deve remover o bounce
    T2  preco de ENTRADA no mid, saida no mid (mid->mid) puro
    T3  entrada no bid/ask OPOSTO ao lado (execucao realista):
          compra paga ask; venda recebe bid. Medir PnL realista.
    T4  retorno medido no proximo MID imediatamente apos o evento
    T5  distancia last-mid no instante do evento (magnitude do bounce)
    T6  o mesmo teste com eventos de delta ZERO (onde o last esta no mid)

    Se o efeito sobrevive no MID, e sinal.
    Se desaparece, e bounce.

FONTE: wbl-db, tick, WINZ26, 16-18/11/2026
"""
import os
import sys
from collections import defaultdict

import numpy as np
import psycopg  # psycopg3 (02/12/2026), era psycopg2
from scipy import stats

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
DIAS = ("2026-11-16", "2026-11-17", "2026-11-18")
HOR = (20, 60, 300)
PREGAO = (10, 17)
BAD_INI = "2026-11-18 14:45:00-03"
BAD_FIM = "2026-11-18 14:46:15-03"


def carrega():
    cn = psycopg.connect(DSN, connect_timeout=5)
    cur = cn.cursor()
    cur.execute(f"""
      select (ts at time zone '{TZ}')::date d, ts, last, bid, ask, volume, lado_inferido
      from tick where symbol=%s and volume>0 and last>0
        and (last::bigint %% 5)=0
        and not (ts between %s and %s)
        and (ts at time zone '{TZ}')::date = any(%s::date[])
      order by ts""", (SYM, BAD_INI, BAD_FIM, list(DIAS)))
    por_dia = defaultdict(list)
    for d, ts, last, bid, ask, vol, lado in cur.fetchall():
        last, bid, ask, vol = float(last), float(bid), float(ask), float(vol)
        if ask <= bid:
            continue
        por_dia[str(d)].append({
            "ts": ts, "last": last, "bid": bid, "ask": ask,
            "mid": (bid + ask) / 2.0, "vol": vol, "lado": int(lado),
            "hora": ts.hour,
        })
    cn.close()
    return por_dia


DADOS = carrega()

print("=" * 78)
print("ETAPA 5.2 — O SINAL SOBREVIVE AO MID? (teste de bid-ask bounce)")
print("=" * 78)

# ─────────────────────────────────────────────── T5: magnitude do bounce
print("\n[T5] DISTANCIA last - mid NO INSTANTE DO EVENTO")
print("     (quanto o last se afasta do centro, por lado)")
for d in DIAS:
    s = [t for t in DADOS[d] if PREGAO[0] <= t["hora"] < PREGAO[1]]
    if not s:
        continue
    comp = [t["last"] - t["mid"] for t in s if t["lado"] > 0]
    vend = [t["last"] - t["mid"] for t in s if t["lado"] < 0]
    zero = [t["last"] - t["mid"] for t in s if t["lado"] == 0]
    print(f"  {d}: compra n={len(comp):>6,} media={np.mean(comp):+6.2f}  "
          f"venda n={len(vend):>6,} media={np.mean(vend):+6.2f}  "
          f"zero n={len(zero):>5,} media={np.mean(zero):+6.2f}")

print("""
  [LEITURA] Se compra tem last > mid e venda tem last < mid, o last carrega
  o lado. A "reversao" pode ser so o preco voltando ao centro.
""")


def seleciona(serie, cooldown=60):
    idx = [i for i, t in enumerate(serie) if i + max(HOR) < len(serie)]
    sel, ult = [], -10**9
    for i in idx:
        if i - ult >= cooldown:
            sel.append(i)
            ult = i
    return sel


def resultado(serie, sel, fun_ret):
    """fun_ret(serie, i, h) -> retorno ou None"""
    out = {h: [] for h in HOR}
    for i in sel:
        sign = 1 if serie[i]["lado"] > 0 else -1 if serie[i]["lado"] < 0 else 0
        for h in HOR:
            r = fun_ret(serie, i, h)
            if r is not None:
                out[h].append((sign, r))
    return out


def sintetiza(out, nome):
    linha = f"  {nome:36s}"
    for h in HOR:
        arr = out[h]
        if len(arr) < 30:
            linha += f" {'—':>9s}"
            continue
        sg = np.array([a[0] for a in arr], dtype=float)
        rt = np.array([a[1] for a in arr], dtype=float)
        rho = stats.spearmanr(sg, rt)[0] if np.std(sg) > 0 else np.nan
        linha += f" {rho:>+9.4f}"
    n = len(out[20])
    print(linha + f"   n={n}")
    return out


# agregar todos os dias
def agrega(fun_ret, nome):
    tot = {h: [] for h in HOR}
    for d in DIAS:
        s = [t for t in DADOS[d] if PREGAO[0] <= t["hora"] < PREGAO[1]]
        sel = seleciona(s)
        r = resultado(s, sel, fun_ret)
        for h in HOR:
            tot[h].extend(r[h])
    return sintetiza(tot, nome)


print("\n[T1-T4] MESMO CONJUNTO DE EVENTOS, SO MUDA O PRECO DE REFERENCIA")
print(f"\n  {'variante':36s} {'rho h20':>9s} {'rho h60':>9s} {'rho h300':>9s}")

# T1: last -> last (Etapa 4 original)
def r_last_last(s, i, h):
    j = i + h
    return None if j >= len(s) else s[j]["last"] - s[i]["last"]

# T2: mid -> mid
def r_mid_mid(s, i, h):
    j = i + h
    return None if j >= len(s) else s[j]["mid"] - s[i]["mid"]

# T3: execucao realista (entra pagando ask / recebendo bid, sai no mid)
def r_exec(s, i, h):
    j = i + h
    if j >= len(s):
        return None
    t = s[i]
    if t["lado"] > 0:
        entrada = t["ask"]        # comprador paga ask
        saida = s[j]["bid"]       # vende no bid ao sair
        return saida - entrada
    if t["lado"] < 0:
        entrada = t["bid"]        # vendedor recebe bid
        saida = s[j]["ask"]       # recomprar no ask
        return entrada - saida
    return None

# T4: last -> mid (sai no centro)
def r_last_mid(s, i, h):
    j = i + h
    return None if j >= len(s) else s[j]["mid"] - s[i]["last"]

a = agrega(r_last_last, "T1  last -> last (Etapa 4)")
b = agrega(r_mid_mid, "T2  mid -> mid  (bounce removido)")
c = agrega(r_exec, "T3  execucao real (ask/bid -> bid/ask)")
d_ = agrega(r_last_mid, "T4  last -> mid (so a entrada no last)")

print(f"\n  {'— controle: delta ZERO (last no mid) —':36s}")
def agrega_zero(fun_ret):
    tot = {h: [] for h in HOR}
    for dia in DIAS:
        s = [t for t in DADOS[dia] if PREGAO[0] <= t["hora"] < PREGAO[1]]
        sel = [i for i in seleciona(s) if s[i]["lado"] == 0]
        r = resultado(s, sel, fun_ret)
        for h in HOR:
            tot[h].extend(r[h])
    # para zeros nao ha sinal; so reporta a media
    for h in HOR:
        arr = tot[h]
        if len(arr) >= 30:
            print(f"    h={h:>3}: n={len(arr):>5} media_last_last="
                  f"{np.mean([x[1] for x in arr]):+.2f}")
    return tot

agrega_zero(r_last_last)

print("\n" + "=" * 78)
print("VEREDITO DO TESTE")
print("=" * 78)
r_last = b[20]
print(f"""
  T1 last->last   rho20 = {a[20][0][0] if False else ''}""")

for nome, out in (("T1 last->last", a), ("T2 mid->mid", b),
                  ("T3 execucao real", c), ("T4 last->mid", d_)):
    sg = np.array([x[0] for x in out[20]], dtype=float)
    rt = np.array([x[1] for x in out[20]], dtype=float)
    rho20 = stats.spearmanr(sg, rt)[0]
    rt60 = np.array([x[1] for x in out[60]], dtype=float)
    sg60 = np.array([x[0] for x in out[60]], dtype=float)
    rho60 = stats.spearmanr(sg60, rt60)[0]
    print(f"  {nome:22s} rho20={rho20:+.4f}  rho60={rho60:+.4f}  "
          f"ret20 medio={rt.mean():+.2f}")
