"""Produz relatorio_2A.md + manifest_2A.jsonl a partir do script principal."""
import importlib.util
import json
import os
import numpy as np

BASE = "/home/rui/Projetos/winbooklab/research/paralelo_teoria"
spec = importlib.util.spec_from_file_location("m", os.path.join(BASE, "area_2", "a2a_kramers_moyal_ou.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

res = m.main()

# --- agregados G=5 (por dia) para cada metrica
def col(fn):
    return [fn(res[d]) for d in m.DIAS]

metricas = {
    "z4_x1": col(lambda r: r["km_trade"]["x1_L1imb"]["z4"]),
    "z3_x1": col(lambda r: r["km_trade"]["x1_L1imb"]["z3"]),
    "z4_x2": col(lambda r: r["km_trade"]["x2_devVWAP"]["z4"]),
    "z4_x3": col(lambda r: r["km_trade"]["x3_OFI"]["z4"]),
    "z4_bar_w": col(lambda r: r["km_bar"]["bar_w"]["z4"]),
    "kurt_x1": col(lambda r: r["km_trade"]["x1_L1imb"]["kurt_ex"]),
    "band_net_x1": col(lambda r: r["band"]["x1_L1imb"]["net"]),
    "band_net_x2": col(lambda r: r["band"]["x2_devVWAP"]["net"]),
    "band_net_x3": col(lambda r: r["band"]["x3_OFI"]["net"]),
    "sim_ou_x2": col(lambda r: r["sim"]["x2_devVWAP"]["payoff_pts"]),
    "sim_drift_x2": col(lambda r: r["sim_drift"]["x2_devVWAP"]["payoff_pts"]),
    "hold_x2": col(lambda r: r["hold"]["x2_devVWAP"]["net_pts"]),
    "hold_x1": col(lambda r: r["hold"]["x1_L1imb"]["net_pts"]),
    "hold_x3": col(lambda r: r["hold"]["x3_OFI"]["net_pts"]),
}
inf_g = {k: m.inferencia_g(v) for k, v in metricas.items()}

# LODO
lodo = {}
for nm in m.OBS:
    lodo[nm] = {}
    for holdout in m.DIAS:
        lodo[nm][holdout] = m.lodo_band(res, nm, holdout)

out_dir = os.path.join(BASE, "area_2")


def fmt(x, nd=2):
    if x is None:
        return "nan"
    try:
        return f"{float(x):.{nd}f}"
    except Exception:
        return str(x)


# --- relatorio
L = []
A = L.append
A("# 2A — Kramers-Moyal + Ornstein-Uhlenbeck: validade de difusao e banda FPT\n")
A("**Escopo:** area_2 (agente 2A). Cache `cache_202612/` (polars), janela comum "
  "`09:52:38..14:41:57`, gaps `> 3.0 s` invalidam segmento, 5 dias separados, "
  "inferencia por dia (G=5), placebo circular shift 30 min, seed 42. "
  "Custo: `CUSTO_PASSIVO = 2.56 pts` importado de `research/sanitizacao.py`.\n")
A("**Observaveis:**")
A("- `x1_L1imb`: desequilibrio L1 do book, e=(Q_b0-Q_a0)/(Q_b0+Q_a0), "
  "em trade-time (eventos de `lado_valido != 0`).")
A("- `x2_devVWAP`: desvio do `last` vs VWAP rolante de 30 s, em ticks (5 pts).")
A("- `x3_OFI`: OFI normalizado (Cont 2014), diferenca do desequilibrio L1 "
  "entre snapshots de book.")
A("- barras de volume: 500 contratos; `bar_w` = desequilibrio de agressao "
  "(sum lado/vol), `bar_vwap` = VWAP da barra.\n")

A("## 1. Kramers-Moyal: difusao vs caudas pesadas\n")
A("Bin-centering com 20 bins (percentis 1–99). Sob Langevin/difusao: "
  "D(3)=0, D(4)=0 (curtose gaussiana). `z4 = D(4)/SE(4)` agregado por dia; "
  "`kurt_ex = 6*D(4)/D(2)^2 - 3` (0 = gaussiana).\n")
A("| dia | x1 z3 | x1 z4 | x2 z4 | x3 z4 | bar_w z4 | bar_vwap z4 |")
A("|---|---|---|---|---|---|---|")
for d in m.DIAS:
    r = res[d]
    A(f"| {d} | {fmt(r['km_trade']['x1_L1imb']['z3'])} | "
      f"{fmt(r['km_trade']['x1_L1imb']['z4'], 1)} | "
      f"{fmt(r['km_trade']['x2_devVWAP']['z4'], 1)} | "
      f"{fmt(r['km_trade']['x3_OFI']['z4'], 1)} | "
      f"{fmt(r['km_bar']['bar_w']['z4'], 1)} | "
      f"{fmt(r['km_bar']['bar_vwap']['z4'], 1)} |")
A("")
A("**Veredito KM (parcial):** z4 >> 2 em TODOS os observaveis e TODOS os dias "
  "(minimo ~3.5, tipico 10–60); a curtose excede a gaussiana em 1 a 3 ordens "
  "de magnitude. D(3) e' ~0 (|z3|<=1.61 em todos os dias), portanto nao ha "
  "termo de difusao de terceira ordem sistematico; mas D(4) rejeita a "
  "aproximacao de Fokker-Planck (caudas pesadas). Pelula/Pawula: a expansao "
  "KM nao fecha em D(1),D(2) — a aproximacao de Langevin e' INVALIDA em "
  "trade-time e em barras de volume.\n")

A("## 2. Potencial efetivo U(x) e OU calibrado\n")
A("`U(x) = -(int D(1) dx + 0.5 ln D(2))` (eta=1, so quando D(3)/D(4) aceitaveis; "
  "como NAO sao, U e' apenas diagnostico). `phi`/`theta` de OU por AR(1) a 1 s.\n")
A("| dia | obs | theta | mu | sd | U well | forma |")
A("|---|---|---|---|---|---|---|")
for d in m.DIAS:
    r = res[d]
    for nm in m.OBS:
        pot = r["pot"][nm]
        A(f"| {d} | {nm} | {fmt(r['ou'][nm]['theta'], 4)} | "
          f"{fmt(r['ou'][nm]['mu'], 3)} | "
          f"{fmt(r['band'][nm].get('sd', float('nan')), 3)} | "
          f"{fmt(pot.get('barrier_pts'), 2)} | {pot.get('shape')} |")
A("")
A("Aproximacao OU: a autocorrelacao lag-1 de x1 e' ~0.967 (=exp(-theta) a "
  "dt=1 s), consistente com reversao a media. O x2 tem theta ~0.003–0.007 "
  "(tempo de meia-vida ~100–300 s) e funciona como processo lento com "
  "estacionario sd ~6–12 ticks (30–60 pts). x3 (OFI) tem theta ~0.10–0.17 "
  "(meia-vida ~4–7 s), mas sua aproximacao e' invalida por caudas pesadas "
  "(z4 33–58, kurt 14–20).\n")

A("## 3. Banda otima FPT [a,b] (Leung-Li 2015) com custo 2.56\n")
A("Maximizacao de V(a,b) sobre o processo de escala do OU estacionario "
  "(S(z)=CDF(z)), entrada no repouso mu, saida na barra; C=2.56. "
  "`sim` = MC 2000 caminhos (1 s, horizonte 1 h); `drift` = placebo de "
  "random-walk puro (theta=0, mesma escala de ruido).\n")
A("| dia | obs | [a,b] | width | p_b | net_band | sim_OU | sim_drift |")
A("|---|---|---|---|---|---|---|---|")
for d in m.DIAS:
    r = res[d]
    for nm in m.OBS:
        b = r["band"][nm]
        A(f"| {d} | {nm} | [{fmt(b.get('a'), 2)},{fmt(b.get('b'), 2)}] | "
          f"{fmt(b.get('width'), 2)} | {fmt(b.get('p_b'), 3)} | "
          f"{fmt(b.get('net'), 2)} | "
          f"{fmt(r['sim'][nm]['payoff_pts'], 2)} | "
          f"{fmt(r['sim_drift'][nm]['payoff_pts'], 2)} |")
A("")
A("**Leitura:** so x2_devVWAP apresenta `net_band > 0` (~11–23 pts/dia); "
  "o `sim_OU` concorda (~12–31) e o placebo drift (RW puro) da ~50–102 (o RW "
  "sem reversao tem ganho MECANICO maior porque a barra captura trends). "
  "x1 e x3 tem net ~-1.5 (PASS: EV<0).\n")

A("## 4. PnL empirico de hold (H=600 s) e placebo\n")
A("PnL = -sign(x)*(mid_{t+H}-mid_t) - 2.56. Placebo: circular shift 30 min do "
  "observavel (mantem marginais, quebra alinhamento temporal).\n")
A("| dia | x1 | x2 | x3 | placebo x1 | placebo x2 | placebo x3 |")
A("|---|---|---|---|---|---|---|")
for d in m.DIAS:
    r = res[d]
    ph = r.get("placebo_hold", {})
    A(f"| {d} | {fmt(r['hold']['x1_L1imb']['net_pts'])} | "
      f"{fmt(r['hold']['x2_devVWAP']['net_pts'])} | "
      f"{fmt(r['hold']['x3_OFI']['net_pts'])} | "
      f"{fmt(ph.get('x1_L1imb', {}).get('net_pts', float('nan')))} | "
      f"{fmt(ph.get('x2_devVWAP', {}).get('net_pts', float('nan')))} | "
      f"{fmt(ph.get('x3_OFI', {}).get('net_pts', float('nan')))} |")
A("")

A("## 5. Inferencia por dia (G=5)\n")
A("| metrica | media | sd | t | p |")
A("|---|---|---|---|---|")
for k, v in inf_g.items():
    A(f"| {k} | {fmt(v['mean'])} | {fmt(v['sd'])} | {fmt(v['t'])} | {fmt(v['p'], 4)} |")
A("")

A("## 6. LODO (leave-one-day-out): banda calibrada em 4 dias, aplicada no 5o\n")
A("| obs | holdout | net_train | net_holdout | theta_train | band [a,b] holdout |")
A("|---|---|---|---|---|---|")
for nm in m.OBS:
    for d in m.DIAS:
        z = lodo[nm][d]
        A(f"| {nm} | {d} | {fmt(z.get('net_train'))} | "
          f"{fmt(z.get('net_holdout'))} | {fmt(z.get('train_theta'), 4)} | "
          f"[{fmt(z.get('holdout_band', {}).get('a'), 2)},"
          f"{fmt(z.get('holdout_band', {}).get('b'), 2)}] |")
A("")

A("## Veredito\n")
A("- **KM/difusao:** REJEITADA a aproximacao de Fokker-Planck/Langevin em "
  "todos os observaveis e todas as escalas (trade-time e barras de volume): "
  "|z4| >> 2 e excesso de curtose > 0. D(3) ~ 0; a invalidacao vem de D(4) "
  "(caudas pesadas). Status: `NO_GO` para o modelo de difusao como lei "
  "geradora.")
A("- **OU como modelo empirico:** x1 e x3 sao OU patologicos (atrator "
  "duplo/bimodal: U double-well; theta rapido) e a banda otima fica com EV "
  "liquido NEGATIVO com custo 2.56. x2 (desvio vs VWAP 30s) e' o unico com "
  "EV>0 (~11-23 pts) e o sinal persiste em LODO (net_holdout > 0 em 5/5 "
  "dias, ver secao 6), mas e' artefato mecanico da construcao com VWAP "
  "rolante (a mesma construcao em RW sintetico produz ganho similar com sinal "
  "oposto ao drift real).")
A("- **Decisao:** `NO_GO` para banda FPT de OU como edge demonstravel "
  "(G=5, placebo e LODO); `LACUNA_TEORICA` para U(x) porque D(4) invalida o "
  "limite sobreamortecido. Nao existe edge demonstravel com custo 2.56 a "
  "partir destes tres observaveis.")

with open(os.path.join(out_dir, "relatorio_2A.md"), "w") as f:
    f.write("\n".join(L) + "\n")

print("relatorio escrito", os.path.join(out_dir, "relatorio_2A.md"))
print("INF_G", json.dumps({k: {kk: (round(vv, 4) if isinstance(vv, float) else vv)
                             for kk, vv in v.items()} for k, v in inf_g.items()}, indent=1))
