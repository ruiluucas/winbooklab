"""Relatorio numerico: extrai das saidas dos trials a tabela por dia (5 dias)
e a tabela por portao P1/P2, para o relatorio.md do Agente A.

Escreve research/agentes/A/tabela_dias.md (tabelas Markdown).
"""
import json
import os
import sys

D = json.load(open(os.path.join('research', 'agentes', 'A',
                                'resultados_a.json')))
B = json.load(open(os.path.join('research', 'agentes', 'A',
                                'baselines_a.json')))
DIAS = ["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11", "2026-12-14"]

LIN = ["| id | hip | sinal | h | c | n_ev | n_dias | dias+ | IC | t_cl | p | "
       "p_wild | bruto | liq_2,5 | liq_7,5 | P1 | P2 |",
       "--|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for r in D:
    LIN.append("| %s | %s | %s | %d | %s | %d | %d | %s | %.4f | %.2f | %.4f | "
               "%s | %.2f | %.2f | %.2f | %s | %s |" % (
                   r['ledger_id'], r['hipotese'], r['nome'], r['horizonte'],
                   r['custo'], r['n_eventos'], r['n_dias'],
                   r['dias_positivos'], r['ic_spearman'], r['ic_t'],
                   r['ic_p'],
                   "%.4f" % r['ic_p_wild'] if isinstance(r['ic_p_wild'], (int, float)) else str(r['ic_p_wild']),
                   r['bruto_mean'], r['liq_passivo_mean'],
                   r['liq_ativo_mean'], r['p1'], r['p2']))

LIN.append("")
LIN.append("## IC por dia (5 pregoes)")
LIN.append("| id | sinal | " + " | ".join(DIAS) + " |")
LIN.append("|---|---|" + "|".join(["---"] * 5) + "|")
for r in D:
    pd = r['por_dia']
    LIN.append("| %s | %s | " % (r['ledger_id'], r['nome']) +
               " | ".join(("+%.4f" % pd[k]['ic']) if k in pd else "-"
                          for k in DIAS) + " |")

LIN.append("")
LIN.append("## Economia por dia (extremo |s|>=p80, sign(s)*alvo em pts)")
for key in ("h15_micro", "h15_I", "h15_ofi1", "h15_ofi5", "h5_micro",
            "h5_ofi1", "h30_ofi1"):
    if key not in B:
        continue
    e = B[key]["extremo_pts"]
    LIN.append("- **%s**: bruto %.2f pts, liq_2.5 %.2f, liq_7.5 %.2f, "
               "n_ext %d; por dia %s" % (
                   key, e['bruto_pts'], e['liq25_pts'], e['liq75_pts'],
                   e['n_ext'], e['por_dia']))

with open(os.path.join('research', 'agentes', 'A', 'tabela_dias.md'), 'w') as fh:
    fh.write("\n".join(LIN) + "\n")
print("\n".join(LIN))
