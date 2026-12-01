"""ETAPA 5.3 — Dependencia temporal e magnitude do sinal restante.

O que sobrou depois de remover o bounce:
    mid->mid  rho20 = +0.0902  (positivo = continuacao)
    execucao  rho20 = -0.0140  (nulo)

Duas perguntas:
    1. O +0.0902 do mid->mid tem significancia real ou e inflado por
       autocorrelacao das observacoes?
    2. Qual a magnitude disponivel, e ela sobrevive ao spread?

METODOS
    - bootstrap em BLOCOS temporais (nao reamostra observacao isolada)
    - autocorrelacao dos retornos e dos sinais
    - tamanho efetivo de amostra
    - por sessao
    - condicional por intensidade (decil), sem escolher threshold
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
COOLDOWN = 60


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

# ─────────────────────────────────────── monta a serie de observacoes
def monta(campo="mid"):
    obs = []
    for d in DIAS:
        s = [t for t in DADOS[d] if PREGAO[0] <= t["hora"] < PREGAO[1]]
        idx = [i for i in range(len(s)) if i + max(HOR) < len(s)]
        ult = -10**9
        for i in idx:
            if i - ult < COOLDOWN:
                continue
            ult = i
            t = s[i]
            sign = 1 if t["lado"] > 0 else -1 if t["lado"] < 0 else 0
            if sign == 0:
                continue
            rec = {"dia": d, "ts": t["ts"], "sign": sign,
                   "vol": t["vol"], "hora": t["hora"],
                   "spread": t["ask"] - t["bid"]}
            for h in HOR:
                j = i + h
                rec[f"ret_{h}"] = s[j][campo] - s[i][campo] if j < len(s) else np.nan
            obs.append(rec)
    return obs


OBS = monta("mid")
print("=" * 78)
print("ETAPA 5.3 — DEPENDENCIA TEMPORAL E MAGNITUDE (retorno no MID)")
print("=" * 78)
print(f"\nobservacoes: {len(OBS):,}")

sign = np.array([o["sign"] for o in OBS], dtype=float)
for h in HOR:
    r = np.array([o[f"ret_{h}"] for o in OBS], dtype=float)
    m = ~np.isnan(r)
    print(f"  h={h:>3}: n={m.sum():>5}  rho={stats.spearmanr(sign[m], r[m])[0]:+.4f}  "
          f"media_ret={r[m].mean():+.3f}  sd={r[m].std():.2f}")

# ─────────────────────────────────────── autocorrelacao
print("\n" + "=" * 78)
print("AUTOCORRELACAO — as 6.716 observacoes sao independentes?")
print("=" * 78)

for h in HOR:
    r = np.array([o[f"ret_{h}"] for o in OBS], dtype=float)
    r = r[~np.isnan(r)]
    ac = [np.corrcoef(r[:-k], r[k:])[0, 1] for k in (1, 2, 3, 5, 10)] if len(r) > 20 else []
    print(f"  ret_{h:>3}: " + "  ".join(f"lag{k}={v:+.3f}" for k, v in zip((1, 2, 3, 5, 10), ac)))

sg = sign
ac_s = [np.corrcoef(sg[:-k], sg[k:])[0, 1] for k in (1, 2, 3, 5, 10)]
print(f"  sinal   : " + "  ".join(f"lag{k}={v:+.3f}" for k, v in zip((1, 2, 3, 5, 10), ac_s)))

print("""
  [METODO] Tamanho efetivo de amostra (quasi-independencia):
           n_eff = n * (1 - rho1) / (1 + rho1)
  (formula de Bartlett para AR(1); rho1 = autocorrelacao de lag 1)
""")
for h in HOR:
    r = np.array([o[f"ret_{h}"] for o in OBS], dtype=float)
    r = r[~np.isnan(r)]
    rho1 = np.corrcoef(r[:-1], r[1:])[0, 1]
    n_eff = len(r) * (1 - rho1) / (1 + rho1)
    print(f"  h={h:>3}: n={len(r):>5}  rho1={rho1:+.3f}  n_eff={n_eff:>8.0f}  "
          f"({100*n_eff/len(r):.0f}% do nominal)")


# ─────────────────────────────────────── bootstrap em blocos
print("\n" + "=" * 78)
print("BOOTSTRAP EM BLOCOS TEMPORAIS")
print("=" * 78)
print("  Reamostra BLOCOS contiguos (preserva a dependencia intra-bloco).")


def boot_blocos(sign, ret, block=100, B=4000, seed=42):
    n = len(sign)
    if n < block * 2:
        return None
    rng = np.random.default_rng(seed)
    nb = int(np.ceil(n / block))
    rhos = []
    for _ in range(B):
        starts = rng.integers(0, n - block, nb)
        idx = np.concatenate([np.arange(s, s + block) for s in starts])[:n]
        s_, r_ = sign[idx], ret[idx]
        if np.std(s_) > 0 and np.std(r_) > 0:
            rhos.append(stats.spearmanr(s_, r_)[0])
    if not rhos:
        return None
    return float(np.percentile(rhos, 2.5)), float(np.percentile(rhos, 97.5))


for h in HOR:
    r = np.array([o[f"ret_{h}"] for o in OBS], dtype=float)
    m = ~np.isnan(r)
    s_, r_ = sign[m], r[m]
    ponto = stats.spearmanr(s_, r_)[0]
    for blk in (50, 200):
        ic = boot_blocos(s_, r_, block=blk)
        if ic:
            cruza = "cruza zero" if ic[0] < 0 < ic[1] else "NAO cruza zero"
            print(f"  h={h:>3} bloco={blk:>3}: rho={ponto:+.4f}  IC95=[{ic[0]:+.3f};{ic[1]:+.3f}]  {cruza}")

# ─────────────────────────────────────── por sessao
print("\n" + "=" * 78)
print("POR SESSAO")
print("=" * 78)
print(f"  {'dia':12s} {'n':>6s} {'rho20':>9s} {'IC95 bloco':>20s} {'ret20 medio':>12s}")
for d in DIAS:
    sub = [o for o in OBS if o["dia"] == d]
    r = np.array([o["ret_20"] for o in sub], dtype=float)
    s_ = np.array([o["sign"] for o in sub], dtype=float)
    m = ~np.isnan(r)
    if m.sum() < 30:
        continue
    rho = stats.spearmanr(s_[m], r[m])[0]
    ic = boot_blocos(s_[m], r[m], block=50, B=2000)
    ics = f"[{ic[0]:+.3f};{ic[1]:+.3f}]" if ic else "—"
    # retorno na direcao do sinal (continuacao)
    dir_ret = (s_[m] * r[m]).mean()
    print(f"  {d:12s} {m.sum():>6} {rho:>+9.4f} {ics:>20s} {dir_ret:>+12.2f}")

# ─────────────────────────────────────── condicional por intensidade
print("\n" + "=" * 78)
print("CONDICIONAL POR INTENSIDADE DE DELTA (decis, sem escolher threshold)")
print("=" * 78)
print("  retorno na DIRECAO do sinal (positivo = continuacao)")

r20 = np.array([o["ret_20"] for o in OBS], dtype=float)
s_ = sign
v_ = np.array([o["vol"] for o in OBS], dtype=float)
m = ~np.isnan(r20)
dirret = s_[m] * r20[m]
vol = v_[m]
dec = np.quantile(vol, np.linspace(0, 1, 11))
print(f"\n  {'decil':>6s} {'n':>6s} {'vol min':>8s} {'vol max':>8s} "
      f"{'ret_dir medio':>14s} {'mediana':>9s} {'sd':>8s}")
for k in range(10):
    lo, hi = dec[k], dec[k + 1]
    sel = (vol >= lo) & (vol <= hi) if k == 9 else (vol >= lo) & (vol < hi)
    if sel.sum() < 20:
        continue
    x = dirret[sel]
    print(f"  {k:>6} {sel.sum():>6} {lo:>8.1f} {hi:>8.1f} "
          f"{x.mean():>+14.3f} {np.median(x):>+9.2f} {x.std():>8.2f}")

# ─────────────────────────────────────── cauda vs distribuido
print("\n" + "=" * 78)
print("O EFEITO E DISTRIBUIDO OU CONCENTRADO NA CAUDA?")
print("=" * 78)
x = dirret
for p in (50, 75, 90, 95, 99):
    lim = np.percentile(np.abs(x), p)
    dentro = x[np.abs(x) <= lim]
    fora = x[np.abs(x) > lim]
    print(f"  |ret| <= p{p:>2} ({lim:>5.1f}): n={len(dentro):>5} media={dentro.mean():+.3f}  "
          f"| acima: n={len(fora):>4} media={fora.mean():+.3f}")

    # contribuicao para a media total
print(f"\n  media global = {x.mean():+.4f}  n={len(x)}")
ordenado = np.sort(x)
for frac in (0.01, 0.05, 0.10):
    k = int(len(x) * frac)
    print(f"  removendo as {frac*100:.0f}% maiores (n={k}): "
          f"media = {ordenado[:-k].mean():+.4f}")
    print(f"  removendo as {frac*100:.0f}% extremas dos 2 lados (n={2*k}): "
          f"media = {np.sort(np.abs(x))[:-k].mean():+.4f} (em |ret|)")

# ─────────────────────────────────────── spread
print("\n" + "=" * 78)
print("SOBREVIVE AO SPREAD?")
print("=" * 78)
sp = np.array([o["spread"] for o in OBS], dtype=float)[m]
print(f"  spread mediano no evento: {np.median(sp):.1f} pts")
print(f"  retorno medio na direcao do sinal (h20): {x.mean():+.3f} pts")
print(f"  retorno medio na direcao do sinal (h60): "
      f"{np.nanmean(s_ * np.array([o['ret_60'] for o in OBS], dtype=float)):+.3f} pts")
print(f"  custo de cruzamento (1 round trip, so spread): {np.median(sp):.1f} pts")
print(f"  razao efeito/custo-spread: {abs(x.mean())/np.median(sp):.4f}")
