"""ETAPA 3 — Analise descritiva dos eventos vs controle.

Regra: apresentar DISTRIBUICAO e comparacao com controle, NAO escolher
threshold vencedor nem declarar edge. Sem holdout, sem otimizacao.

FONTE: /tmp/etapa3_v2.json (gerado por etapa3_mecanismos_v2.py)
"""
import json
import statistics as st
from collections import defaultdict

D = json.load(open("/tmp/etapa3_v2.json"))
HOR = (20, 60, 300)


def resumo(vals):
    if not vals:
        return None
    vals = sorted(vals)
    n = len(vals)
    med = st.median(vals)
    media = sum(vals) / n
    if n > 2:
        sd = st.stdev(vals)
        se = sd / (n ** 0.5)
        lo, hi = media - 1.96 * se, media + 1.96 * se
    else:
        sd = se = lo = hi = None
    return {"n": n, "media": media, "mediana": med, "sd": sd, "se": se,
            "lo": lo, "hi": hi,
            "p10": vals[int(0.1 * n)], "p90": vals[int(0.9 * n)],
            "min": vals[0], "max": vals[-1]}


def mostra(titulo, r):
    if not r:
        print(f"  {titulo:26s} — sem dados")
        return
    ic = f"[{r['lo']:+6.2f};{r['hi']:+6.2f}]" if r["lo"] is not None else "     (n<3)   "
    print(f"  {titulo:26s} n={r['n']:>5}  media={r['media']:+7.2f}  "
          f"mediana={r['mediana']:+6.1f}  IC95={ic}")


print("=" * 78)
print("ETAPA 3 — DESCRITIVO: evento vs controle")
print("=" * 78)
print("\nUnidade: pontos do WIN. Retorno medido do preco do evento ao")
print("preco h ticks depois. Sem custo aplicado (nao ha estrategia ainda).")

# ───────────────────────────────────── controle por dia
print("\n" + "=" * 78)
print("BASE DE CONTROLE (todos os instantes elegiveis)")
print("=" * 78)
for dia, ctrl in D["controle"].items():
    print(f"\n{dia}  (n={len(ctrl):,})")
    for h in HOR:
        vals = [c[f"ret_{h}"] for c in ctrl if c.get(f"ret_{h}") is not None]
        r = resumo(vals)
        mostra(f"ret_{h}", r)

# ───────────────────────────────────── eventos
for mec in ("absorcao", "exaustao", "rompimento", "rejeicao"):
    print("\n" + "=" * 78)
    print(f"{mec.upper()}")
    print("=" * 78)

    todos_por_dia = {}
    for dia, evs in D["eventos"].items():
        lst = evs.get(mec, [])
        todos_por_dia[dia] = lst
        if not lst:
            print(f"\n  {dia}: nenhum evento")
            continue
        print(f"\n  {dia}  (n={len(lst)})")
        for h in HOR:
            vals = [e[f"ret_{h}"] for e in lst if e.get(f"ret_{h}") is not None]
            mostra(f"ret_{h}", resumo(vals))

        # controle do mesmo dia, para comparar
        ctrl = D["controle"].get(dia, [])
        print(f"    {'— controle do dia —':26s}")
        for h in HOR:
            vals = [c[f"ret_{h}"] for c in ctrl if c.get(f"ret_{h}") is not None]
            mostra(f"ret_{h}", resumo(vals))

    # agregado dos 2 dias
    allv = []
    for lst in todos_por_dia.values():
        allv.extend(lst)
    print(f"\n  AGREGADO (n={len(allv)})")
    for h in HOR:
        vals = [e[f"ret_{h}"] for e in allv if e.get(f"ret_{h}") is not None]
        mostra(f"ret_{h}", resumo(vals))

# ───────────────────────────────────── a pergunta central
print("\n" + "=" * 78)
print("A PERGUNTA CENTRAL")
print("=" * 78)
print("""
  O contexto de volume (estar em POC/HVN/LVN) muda a relacao entre
  agressao e retorno futuro?

  Teste: dentro do controle, separar instantes que estao em POC/HVN dos
  que nao estao, e comparar o retorno condicionado ao sinal do delta.
""")

for dia, ctrl in D["controle"].items():
    print(f"\n{dia}")
    print(f"  {'grupo':34s} {'n':>7s} {'ret60 media':>13s} {'ret60 med':>10s}")
    for nome, filtro in (
        ("em POC/HVN, delta > 0", lambda c: (c["no_poc"] or c["no_hvn"]) and c["delta"] > 0),
        ("em POC/HVN, delta < 0", lambda c: (c["no_poc"] or c["no_hvn"]) and c["delta"] < 0),
        ("fora de ref, delta > 0", lambda c: not (c["no_poc"] or c["no_hvn"]) and c["delta"] > 0),
        ("fora de ref, delta < 0", lambda c: not (c["no_poc"] or c["no_hvn"]) and c["delta"] < 0),
    ):
        sub = [c["ret_60"] for c in ctrl if filtro(c) and c.get("ret_60") is not None]
        if sub:
            print(f"  {nome:34s} {len(sub):>7,} {sum(sub)/len(sub):>+13.3f} {st.median(sub):>+10.2f}")

print("\n  [LEITURA] Se o contexto de volume acrescenta informacao, a diferenca")
print("            entre 'em POC/HVN' e 'fora de ref' deve existir para o MESMO")
print("            sinal de delta. Sem isso, o volume nao adiciona nada.")

# ───────────────────────────────────── frequencia por dia
print("\n" + "=" * 78)
print("FREQUENCIA POR DIA")
print("=" * 78)
print(f"  {'mecanismo':14s} {'17/11':>8s} {'18/11':>8s} {'total':>8s}")
for mec in ("absorcao", "exaustao", "rompimento", "rejeicao"):
    a = len(D["eventos"].get("2026-11-17", {}).get(mec, []))
    b = len(D["eventos"].get("2026-11-18", {}).get(mec, []))
    print(f"  {mec:14s} {a:>8} {b:>8} {a+b:>8}")

print("""
  [LIMITACAO] 2 dias. Qualquer "media" aqui e descricao de 2 sessoes,
              nao estimativa de efeito. O IC calculado assume independencia
              que NAO existe (eventos sobrepostos, mesmo dia).
              Com cooldown de 60 ticks a sobreposicao e reduzida, nao eliminada.""")

# ───────────────────────────────────── features registradas
print("\n" + "=" * 78)
print("FEATURES REGISTRADAS POR EVENTO (conforme solicitado)")
print("=" * 78)
campos = ["dist_poc", "dist_hvn", "dist_lvn", "vol", "delta", "eficiencia",
          "ret_20", "ret_60", "ret_300"]
print(f"  {'campo':14s} {'absorcao':>10s} {'exaustao':>10s} {'rompimento':>11s} {'rejeicao':>10s}")
for campo in campos:
    linha = f"  {campo:14s}"
    for mec in ("absorcao", "exaustao", "rompimento", "rejeicao"):
        allv = []
        for lst in D["eventos"].values():
            allv.extend(lst.get(mec, []))
        vals = [e.get(campo) for e in allv if e.get(campo) is not None]
        linha += f" {(f'{sum(vals)/len(vals):.2f}' if vals else '—'):>10}"
    print(linha)
print("\n  [FALTA] profundidade do book e alteracao de liquidez passiva nao")
print("          foram calculadas nesta rodada — o motor v2 nao carregou o book.")
print("          Fica para a proxima fase, junto com OFI (Etapa 4).")
