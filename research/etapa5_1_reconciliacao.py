"""ETAPA 5.1 — RECONCILIACAO M1 vs Etapa 4: uma variavel por vez.

CONTRADICAO A RESOLVER
    M1 (mecanismos.py)   : agressao prevê CONTINUACAO  (media bruta negativa
                           medida como "aposta contra o agressor")
    Etapa 4              : delta prevê REVERSAO       (correlacao negativa
                           entre delta e retorno futuro)

HIPOTESES DE DIFERENCA (todas testadas isoladamente)
    H1  CONVENCAO DE SINAL
        M1 faz `rs.append(-r if lado>0 else r)` = aposta CONTRA o agressor.
        Um resultado negativo em M1 significa que a aposta contra perdeu,
        ou seja: o preco CONTINUOU. Etapa 4 correlaciona delta (com sinal
        bruto) com retorno. Correlacao negativa = preco reverte.
        => se a algebra bate, NAO HA CONTRADICAO. As duas dizem o mesmo.

    H2  PRECO DE REFERENCIA
        M1 mede retorno no MID (bid+ask)/2.
        Etapa 4 mede retorno no LAST (preco do negocio).
        O last alterna entre bid e ask => bid-ask bounce de ate 5 pts.
        Isso pode criar correlacao espuria com o delta (o proprio last
        define o lado e o retorno).

    H3  UNIDADE / COOLDOWN
        M1: dedup exigindo distancia >= h + 30 ticks.
        Etapa 4: bloco fixo de 60 ticks, pega o primeiro de cada bloco.
        Cooldown diferente muda a sobreposicao.

    H4  HORIZONTE
        M1: 20/60/300. Etapa 4: 20/60/300. Iguais.
        Mas M1 usa h=max(HORIZONTES)=300 no dedup.

    H5  FILTRO DE PREGAO
        M1: nao filtra pregao.
        Etapa 4: filtra 10-17h.

    H6  GRADE DE PRECO
        M1: sem filtro de grade.
        Etapa 4: last % 5 == 0.

METODO
    Um unico pipeline parametrizado. Comeca em M1 e vai trocando UMA
    coisa por vez ate chegar em Etapa 4. Reporta o coeficiente em cada passo.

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
      from tick
      where symbol=%s and volume>0 and last>0
      order by ts""", (SYM,))
    por_dia = defaultdict(list)
    for d, ts, last, bid, ask, vol, lado in cur.fetchall():
        d = str(d)
        if d not in DIAS:
            continue
        last, bid, ask, vol = float(last), float(bid), float(ask), float(vol)
        if ask <= bid:
            continue
        por_dia[d].append({
            "ts": ts, "last": last, "bid": bid, "ask": ask,
            "mid": (bid + ask) / 2.0, "vol": vol, "lado": int(lado),
            "hora": ts.hour,
        })
    cn.close()
    return por_dia


DADOS = carrega()
print("=" * 78)
print("RECONCILIACAO M1 vs ETAPA 4 — uma variavel por vez")
print("=" * 78)
print("\nticks carregados:")
for d in DIAS:
    print(f"  {d}: {len(DADOS.get(d, [])):,}")


def filtra(serie, pregao=False, grade=False, sem_bad=False):
    out = []
    for t in serie:
        if pregao and not (PREGAO[0] <= t["hora"] < PREGAO[1]):
            continue
        if grade and (t["last"] % 5) != 0:
            continue
        if sem_bad and BAD_INI <= t["ts"].isoformat()[:19] <= BAD_FIM:
            continue
        out.append(t)
    return out


def retorno(serie, i, h, campo):
    j = i + h
    if j >= len(serie):
        return None
    return serie[j][campo] - serie[i][campo]


def roda(campo="mid", inverter=True, cooldown_modo="h+30", pregao=False,
         grade=False, sem_bad=False, com_zeros=True):
    """Reproduz um dos dois experimentos.

    campo ........ 'mid' (M1) ou 'last' (Etapa4)
    inverter ..... True = aposta CONTRA o agressor (M1)
                   False = correlacao direta delta vs retorno (Etapa4)
    cooldown_modo  'h+30' (M1) | 'bloco60' (Etapa4)
    """
    todos_r = []
    por_h = {h: [] for h in HOR}
    por_dia = {d: {h: [] for h in HOR} for d in DIAS}

    for d in DIAS:
        s = filtra(DADOS.get(d, []), pregao=pregao, grade=grade, sem_bad=sem_bad)
        if not s:
            continue

        idx = [i for i, t in enumerate(s)
               if (t["lado"] != 0 or com_zeros) and i + max(HOR) < len(s)]
        if not idx:
            continue

        if cooldown_modo == "h+30":
            sel, ult = [], -10**9
            for i in idx:
                if i - ult >= max(HOR) + 30:
                    sel.append(i)
                    ult = i
        else:  # bloco60
            sel = []
            ult = -10**9
            for i in idx:
                if i - ult >= 60:
                    sel.append(i)
                    ult = i

        for i in sel:
            lado = s[i]["lado"]
            sign = 1 if lado > 0 else -1 if lado < 0 else 0
            if sign == 0 and not com_zeros:
                continue
            for h in HOR:
                r = retorno(s, i, h, campo)
                if r is None:
                    continue
                x = r if not inverter else (-r if sign > 0 else r if sign < 0 else r)
                por_h[h].append((sign, r, x))
                por_dia[d][h].append((sign, r, x))
                if h == 20:
                    todos_r.append((sign, r))

    res = {"n": len(todos_r)}
    for h in HOR:
        arr = por_h[h]
        if len(arr) < 30:
            res[h] = None
            continue
        signs = np.array([a[0] for a in arr], dtype=float)
        rets = np.array([a[1] for a in arr], dtype=float)
        # correlacao entre sinal do delta e retorno BRUTO (sempre a mesma metrica)
        if np.std(signs) > 0 and np.std(rets) > 0:
            rho, p = stats.spearmanr(signs, rets)
        else:
            rho, p = np.nan, np.nan
        media_bruta = rets.mean()
        # o que cada experimento reporta
        if inverter:
            # M1: aposta contra. resultado negativo = continuacao
            media_exp = np.mean([a[2] for a in arr])
        else:
            media_exp = media_bruta
        res[h] = {"n": len(arr), "rho": rho, "p": p,
                  "media_bruta": media_bruta, "media_exp": media_exp}

    res["por_dia"] = {}
    for d in DIAS:
        res["por_dia"][d] = {}
        for h in HOR:
            arr = por_dia[d][h]
            if len(arr) < 30:
                res["por_dia"][d][h] = None
                continue
            signs = np.array([a[0] for a in arr], dtype=float)
            rets = np.array([a[1] for a in arr], dtype=float)
            rho = stats.spearmanr(signs, rets)[0] if np.std(signs) > 0 else np.nan
            res["por_dia"][d][h] = {"n": len(arr), "rho": rho,
                                    "media_bruta": rets.mean()}
    return res


def linha(nome, r):
    if r is None or r.get(20) is None:
        print(f"  {nome:42s} n=—")
        return
    a = r[20]
    b = r[60] if r.get(60) else {"rho": np.nan}
    c = r[300] if r.get(300) else {"rho": np.nan}
    print(f"  {nome:42s} n={r['n']:>6}  rho20={a['rho']:>+7.4f} "
          f"rho60={b['rho']:>+7.4f} rho300={c['rho']:>+7.4f}  "
          f"ret20_bruto={a['media_bruta']:>+7.2f}")


print("\n" + "=" * 78)
print("PASSO 0 — REPRODUCAO DOS DOIS EXPERIMENTOS ORIGINAIS")
print("=" * 78)

print("\n  [M1 original] mid, aposta contra o agressor, cooldown h+30, sem pregao, sem grade")
m1 = roda(campo="mid", inverter=True, cooldown_modo="h+30",
          pregao=False, grade=False)
linha("M1 reproduzido", m1)
print(f"    media da aposta contra (h20/60/300): "
      f"{m1[20]['media_exp']:+.2f} / {m1[60]['media_exp']:+.2f} / {m1[300]['media_exp']:+.2f}")
print(f"    (negativo = aposta contra PERDEU = preco CONTINUOU)")

print("\n  [Etapa 4 original] last, correlacao direta, bloco60, pregao 10-17, grade 5")
e4 = roda(campo="last", inverter=False, cooldown_modo="bloco60",
          pregao=True, grade=True, sem_bad=True)
linha("Etapa 4 reproduzido", e4)

print("\n  [LEITURA IMEDIATA]")
print("    rho negativo em ambos significa a MESMA coisa: delta alto -> retorno baixo.")
print("    M1 chama isso de 'aposta contra perde' (continuacao do agressor).")
print("    Etapa 4 chama isso de 'reversao'.")
print("    Se os dois rhos forem negativos, NAO HA CONTRADICAO — ha duas")
print("    descricoes verbais do mesmo sinal.")

print("\n" + "=" * 78)
print("PASSO 1..6 — TROCA UMA VARIAVEL POR VEZ (partindo de M1)")
print("=" * 78)

passos = [
    ("M1 base", dict(campo="mid", inverter=True, cooldown_modo="h+30",
                     pregao=False, grade=False, sem_bad=False)),
    ("+ pregao 10-17", dict(campo="mid", inverter=True, cooldown_modo="h+30",
                            pregao=True, grade=False, sem_bad=False)),
    ("+ grade de 5 pts", dict(campo="mid", inverter=True, cooldown_modo="h+30",
                              pregao=True, grade=True, sem_bad=False)),
    ("+ exclui janela 0,5pt", dict(campo="mid", inverter=True, cooldown_modo="h+30",
                                   pregao=True, grade=True, sem_bad=True)),
    ("+ cooldown bloco60", dict(campo="mid", inverter=True, cooldown_modo="bloco60",
                                pregao=True, grade=True, sem_bad=True)),
    ("+ preco = last (era mid)", dict(campo="last", inverter=True, cooldown_modo="bloco60",
                                      pregao=True, grade=True, sem_bad=True)),
]

print(f"\n  {'passo':42s} {'n':>7s}  {'rho20':>8s} {'rho60':>8s} {'rho300':>8s}")
anterior = None
for nome, kw in passos:
    r = roda(**kw)
    if r.get(20):
        print(f"  {nome:42s} {r['n']:>7}  {r[20]['rho']:>+8.4f} "
              f"{(r[60]['rho'] if r.get(60) else float('nan')):>+8.4f} "
              f"{(r[300]['rho'] if r.get(300) else float('nan')):>+8.4f}")
    else:
        print(f"  {nome:42s} {r['n']:>7}  —")

print("\n" + "=" * 78)
print("PASSO FINAL — teste do BID-ASK BOUNCE")
print("=" * 78)
print("""
  Se o efeito vier do last alternando entre bid e ask, entao medir o
  retorno no MID deve REMOVER boa parte dele. O last carrega o proprio
  lado da agressao: compra ocorre no ask (preco alto), venda no bid
  (preco baixo). Isso gera reversao mecanica por construcao.
""")

print("  (a) mesmo pipeline Etapa 4, mas retorno no LAST:")
e4_last = roda(campo="last", inverter=False, cooldown_modo="bloco60",
               pregao=True, grade=True, sem_bad=True)
linha("Etapa 4 / retorno last", e4_last)
print("\n  (b) mesmo pipeline Etapa 4, mas retorno no MID:")
e4_mid = roda(campo="mid", inverter=False, cooldown_modo="bloco60",
              pregao=True, grade=True, sem_bad=True)
linha("Etapa 4 / retorno mid", e4_mid)

print(f"\n  rho20: last={e4_last[20]['rho']:+.4f}  mid={e4_mid[20]['rho']:+.4f}  "
      f"removido={100*(1-e4_mid[20]['rho']/e4_last[20]['rho']):.0f}%")
print(f"  rho60: last={e4_last[60]['rho']:+.4f}  mid={e4_mid[60]['rho']:+.4f}  "
      f"removido={100*(1-e4_mid[60]['rho']/e4_last[60]['rho']):.0f}%")

print("\n" + "=" * 78)
print("POR DIA — os dois experimentos")
print("=" * 78)
print(f"\n  {'experimento':26s}", end="")
for d in DIAS:
    print(f" {d[5:]:>9s}", end="")
print()
for nome, r in (("M1 original (mid)", m1), ("Etapa 4 (last)", e4),
                ("Etapa 4 (mid)", e4_mid)):
    print(f"  {nome:26s}", end="")
    for d in DIAS:
        v = r["por_dia"][d].get(20)
        print(f" {v['rho']:>+9.4f}" if v else f" {'—':>9s}", end="")
    print(f"   (rho h20)")
