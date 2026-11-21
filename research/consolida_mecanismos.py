"""Consolida os 4 mecanismos: tabela completa, bootstrap por dia, Holm.

LEITURA
    Cada mecanismo tem retorno BRUTO pelo mid. O liquido sai subtraindo o
    custo do cenario. Se o bruto nao passa de 7,6 pts (cenario otimista), o
    mecanismo nao tem chance — nao vale nem discutir.

    Holm corrige as 12 comparacoes (4 mecanismos x 3 horizontes).
"""
import json
import sys

import numpy as np

RNG = np.random.default_rng(42)
CENARIOS = {"otimista": 7.6, "realista": 12.6, "pessimista": 22.6}

d = json.load(open("/tmp/mecanismos.json"))


def boot_dias(por_dia, n=8000):
    """Reamostra DIAS. Com 4 clusters o IC e fraco — reporto como tal."""
    # por_dia aqui e uma LISTA de medias (1 por dia), nao dict
    dias = [np.atleast_1d(x) for x in por_dia]
    if len(dias) < 2:
        return None
    med = []
    for _ in range(n):
        idx = RNG.integers(0, len(dias), len(dias))
        todos = np.concatenate([dias[i] for i in idx])
        med.append(todos.mean())
    med = np.array(med)
    return float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5)), float(np.mean(med > 0) * 100)


print("=" * 92)
print("MAGNITUDE BRUTA POR MECANISMO (retorno do mid, pts)")
print("=" * 92)
print(f"{'mec':4s} {'H':>5s} {'n indep':>8s} {'media':>8s} {'mediana':>8s} "
      f"{'placebo':>8s} {'dif':>7s} {'pior dia':>9s} {'melhor dia':>10s}")
print("-" * 92)

linhas = []
for mec in ("M1", "M2", "M3"):
    for h in ("20", "60", "300"):
        medias, ns, meds = [], [], []
        placebo = None
        for dia, r in d[mec].items():
            if not r or not r.get("h"):
                continue
            x = r["h"].get(h)
            if not x:
                continue
            medias.append(x["media"])
            meds.append(x["mediana"])
            ns.append(x["n"])
            if x.get("placebo_media") is not None:
                placebo = x["placebo_media"]
        if not medias:
            continue
        m = sum(medias) / len(medias)
        linha = {
            "mec": mec, "h": int(h), "n": sum(ns),
            "media": m, "mediana": sum(meds) / len(meds),
            "placebo": placebo,
            "dif": (m - placebo) if placebo is not None else None,
            "pior": min(medias), "melhor": max(medias),
            "por_dia": medias,
        }
        linhas.append(linha)
        print(f"{mec:4s} {h:>5s} {sum(ns):>8,} {m:>+8.2f} {linha['mediana']:>+8.1f} "
              f"{(f'{placebo:+.2f}' if placebo is not None else '—'):>8s} "
              f"{(f'{linha['dif']:+.2f}' if linha['dif'] is not None else '—'):>7s} "
              f"{min(medias):>+9.2f} {max(medias):>+10.2f}")

print("\n" + "=" * 92)
print("RESULTADO POR DIA (nunca esconder dia negativo)")
print("=" * 92)
for mec in ("M1", "M2", "M3"):
    print(f"\n{mec}:")
    dias = sorted(d[mec].keys())
    print(f"  {'dia':12s}" + "".join(f"{h+'t':>9s}" for h in ("20", "60", "300")))
    for dia in dias:
        r = d[mec][dia]
        if not r or not r.get("h"):
            continue
        vals = []
        for h in ("20", "60", "300"):
            x = r["h"].get(h)
            vals.append(f"{x['media']:+9.2f}" if x else f"{'—':>9s}")
        print(f"  {dia:12s}" + "".join(vals))

print("\n" + "=" * 92)
print("LIQUIDO NOS 3 CENARIOS")
print("=" * 92)
print(f"{'mec':4s} {'H':>5s} {'bruto':>8s}" + "".join(f"{c:>14s}" for c in CENARIOS))
print("-" * 92)
for l in linhas:
    cel = "".join(f"{l['media']-c:>+14.2f}" for c in CENARIOS.values())
    print(f"{l['mec']:4s} {l['h']:>5d} {l['media']:>+8.2f}{cel}")

# ---- Holm sobre as 12 ----
print("\n" + "=" * 92)
print("BOOTSTRAP POR DIA + HOLM")
print("=" * 92)
print("ATENCAO: 4 clusters diarios. O IC abaixo e FRACO por construcao —")
print("nao confunde precisao numerica com evidencia.\n")

ps = []
for l in linhas:
    b = boot_dias(np.array(l["por_dia"]))
    if b:
        lo, hi, prob = b
        l["ic"] = (lo, hi, prob)
        # p unilateral aproximado: fracao de reamostras <= 0
        p = 1 - prob / 100 if l["media"] > 0 else prob / 100
        l["p"] = min(1.0, max(0.0, p))
        ps.append(l)

ps.sort(key=lambda x: x.get("p", 1))
m = len(ps)
alfa = 0.05
print(f"{'mec':4s} {'H':>5s} {'media':>8s} {'IC95 (dias)':>22s} {'p':>7s} {'Holm':>7s} {'passa':>6s}")
print("-" * 92)
for i, l in enumerate(ps):
    if "ic" not in l:
        continue
    lim = alfa / (m - i)
    ok = l["p"] <= lim
    print(f"{l['mec']:4s} {l['h']:>5d} {l['media']:>+8.2f} "
          f"[{l['ic'][0]:+7.2f}; {l['ic'][1]:+7.2f}] {l['p']:>7.3f} {lim:>7.4f} "
          f"{'SIM' if ok else 'nao':>6s}")

print("\n" + "=" * 92)
print("M4 — nao medido")
print("=" * 92)
for dia, r in d["M4"].items():
    if "excluido" in r:
        print(f"  {dia}: EXCLUIDO — {r['excluido']}")
    else:
        print(f"  {dia}: {r['n_bruto']:,} reposicoes aparentes — SEM retorno medido")
print("\n  M4 tem contagem mas nao tem horizonte: faltou alinhar o snapshot de")
print("  book com o tick para medir retorno. Contagem sozinha nao decide nada.")
