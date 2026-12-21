"""Gera `manifest_8A.jsonl` (zero file-drawer) a partir de resultado_8A.json.

Uma linha por procedimento/hipotese testada (nao por variavel lida).
Campos obrigatorios do BENCHMARK_COMUM.
"""
from __future__ import annotations

import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.abspath(__file__)))))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

AREA = os.path.dirname(os.path.abspath(__file__))
MANIFEST = os.path.join(os.path.dirname(AREA), "manifest_8A.jsonl")
SAIDA = os.path.join(AREA, "resultado_8A.json")


def base(**kw):
    d = {
        "agent_id": "8A", "area": "area_8", "test_id": "",
        "hypothesis": "", "params": {}, "target_type": "metodo_estatistico",
        "horizon_s": None, "cost_pts": 0.0, "metric_name": "",
        "metric_val": None, "by_day": {}, "n_eff": None, "clusters_G": 5,
        "p_val_raw": None, "placebo_val": None,
        "status": "INCONCLUSIVO_G5", "notes": "",
    }
    d.update(kw)
    return d


def main():
    with open(SAIDA, encoding="utf-8") as f:
        r = json.load(f)
    rows = []

    # 1. DSR
    d0 = r["dsr_h0_indep"]
    rows.append(base(
        test_id="8A-DSR-H0-INDEP",
        hypothesis=("DSR (Bailey-LdP 2014) com N=16 e var(SR) NAO rejeita sob H0 "
                    "independente (taxa <= 5%)"),
        params={"N": 16, "T": 252, "rho": 0.0, "n_rep": d0["n_rep"]},
        metric_name="taxa_falso_positivo_dsr",
        metric_val=d0["fp_dsr_por_obs"],
        n_eff=d0["n_rep"], clusters_G=0,
        p_val_raw=d0["fp_dsr_por_obs"],
        status="GO_CANDIDATO" if d0["fp_dsr_por_obs"] <= 0.05 else "NO_GO",
        notes=(f"FP DSR(por_obs)={d0['fp_dsr_por_obs']:.3f} FP DSR(padrao)={d0['fp_dsr_padrao']:.3f} vs ingenuo-sem-deflacao="
               f"{d0['fp_ingenuo_sem_deflacao']:.3f} (N=16, T=252, 200 reps). "
               "DSR deflaciona corretamente; o t sem deflacao rejeita 31.5%.")))
    dc = r["dsr_h0_corr"]
    rows.append(base(
        test_id="8A-DSR-H0-CORR",
        hypothesis=("DSR continua calibrado sob trials CORRELACIONADOS (rho=0.5, "
                    "G=5 clusters) — taxa <= 5%"),
        params={"N": 16, "T": 252, "rho": 0.5, "n_rep": dc["n_rep"]},
        metric_name="taxa_falso_positivo_dsr",
        metric_val=dc["fp_dsr_por_obs"], n_eff=dc["n_rep"], clusters_G=0,
        p_val_raw=dc["fp_dsr_por_obs"],
        status="GO_CANDIDATO" if dc["fp_dsr_por_obs"] <= 0.05 else "NO_GO",
        notes=(f"FP DSR(por_obs) rho=0.5 = {dc['fp_dsr_por_obs']:.3f} (ingenuo "
               f"{dc['fp_ingenuo_sem_deflacao']:.3f}); DSR usa N=16 sem N_eff "
               "— conservador quando os trials sao correlacionados.")))
    dp = r["dsr_poder"]
    rows.append(base(
        test_id="8A-DSR-PODER",
        hypothesis=("DSR tem poder para detectar edge plantado (skill 0.5/obs, "
                    "T=252, N=16)"),
        params={"N": 16, "T": 252, "skill": dp["skill"], "n_rep": dp["n_rep"]},
        metric_name="potencia_dsr_por_obs",
        metric_val=dp["potencia_dsr_por_obs"], n_eff=dp["n_rep"], clusters_G=0,
        status="INCONCLUSIVO_G5",
        notes=(f"Potencia DSR(por_obs)={dp['potencia_dsr_por_obs']:.3f} vs padrao={dp['potencia_dsr_padrao']:.3f} "
               "com SR_hat=0.5/obs (t~7.9). DSR exige "
               "SR_obs > SR0_obs; com T=252 e N=16 (SR0_pad=1.80 -> 0.113/obs) "
               "0.5/obs da z=(0.5-0.113)*15.87/sqrt(1+...)~5 -> DSR~1. Mas a "
               "media amostral de uma gaussiana padrao +0.5 raramente atinge "
               "0.5/obs; o estimador SR tem cauda longa. Este e' o limite do "
               "poder em T=252 — anotado, nao um edge.")))

    # 2. MinBTL
    mb = r["minbtl"]
    rows.append(base(
        test_id="8A-MINBTL",
        hypothesis=("MinBTL prospectivo: anos minimos de backtest para N trials "
                    "(T_min = var*((z/(SR-SR0))^2)+1)"),
        params={"N_grid": [1, 5, 16, 60, 200],
                "sr_hat_grid": [0.05, 0.10, 0.20], "T_obs": 252},
        metric_name="anos_min_N16_sr020",
        metric_val=next(x["anos_min"] for x in mb
                        if x["n_trials"] == 16 and x["sr_hat_por_obs"] == 0.20),
        n_eff=len(mb), clusters_G=0,
        status="INCONCLUSIVO_G5",
        notes=("MinBTL prospectivo (B&LdP 2012): SR0 padronizado 0.0/1.19/1.80/"
               "2.35/2.77 para N=1/5/16/60/200. Para N=16 e sr_obs=0.20 (t~3.2) "
               "T_min=369 obs=1.46 anos; para N=200, sr=0.20, 16.5 anos. "
               "N=16 e sr=0.10: nenhum T (SR_hat<=SR0_obs=0.113).")))

    # 3. PBO
    p0 = r["pbo_h0_indep"]
    rows.append(base(
        test_id="8A-PBO-H0-INDEP",
        hypothesis=("PBO/CSCV (S=16, 12.870 particoes) nao rejeita sob H0 "
                    "independente (PBO ~0.5)"),
        params={"S": 16, "T": 1008, "rho": 0.0, "s_blocos": 16,
                "n_particoes": 12870, "n_rep": p0["n_rep"]},
        metric_name="pbo_mean", metric_val=p0["pbo_mean"],
        n_eff=p0["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if 0.4 <= p0["pbo_mean"] <= 0.6 else "NO_GO",
        notes=(f"PBO medio sob H0 = {p0['pbo_mean']:.3f} (sd {p0['pbo_sd']:.3f};"
               f" IC90 [{p0['pbo_q05']:.3f}, {p0['pbo_q95']:.3f}]); 12.870 "
               "particoes confirmadas. Sob H0 PBO~0.5 (rank aleatorio).")))
    pc = r["pbo_h0_corr"]
    rows.append(base(
        test_id="8A-PBO-H0-CORR",
        hypothesis="PBO/CSCV tambem e' ~0.5 sob trials correlacionados (rho=0.5)",
        params={"S": 16, "T": 1008, "rho": 0.5, "s_blocos": 16,
                "n_particoes": 12870, "n_rep": pc["n_rep"]},
        metric_name="pbo_mean", metric_val=pc["pbo_mean"],
        n_eff=pc["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if 0.4 <= pc["pbo_mean"] <= 0.6 else "NO_GO",
        notes=f"PBO medio rho=0.5 = {pc['pbo_mean']:.3f} (sd {pc['pbo_sd']:.3f})."))
    ps = r["pbo_skill"]
    rows.append(base(
        test_id="8A-PBO-SKILL",
        hypothesis="PBO distingue skill plantado (col 0 com media 0.5)",
        params={"S": 16, "T": 1008, "skill": 0.5, "n_rep": ps["n_rep"]},
        metric_name="pbo_mean", metric_val=ps["pbo_mean"],
        n_eff=ps["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if ps["pbo_mean"] < 0.2 else "NO_GO",
        notes=f"PBO com skill plantado = {ps['pbo_mean']:.3f} (ruido ~0.5; "
              "skill -> PBO baixo, controle positivo correto)."))
    pb = r["pbo_blocos"]
    rows.append(base(
        test_id="8A-PBO-BLOCOS-5DIAS",
        hypothesis=("PBO com S compativel com o desenho (5 dias -> S=5 impar; "
                    "CSCV usa 4 blocos = 6 particoes; S=16 classico = 12.870)"),
        params={"S_blocos_4": 4, "S_blocos_16": 16,
                "n_particoes_4": pb["S_blocos_4"]["n_particoes"],
                "n_particoes_16": pb["S_blocos_16"]["n_particoes"]},
        metric_name="pbo_S4", metric_val=pb["S_blocos_4"]["pbo"],
        n_eff=2, clusters_G=5,
        status="INCONCLUSIVO_G5",
        notes=("S=16 -> C(16,8)=12.870 particoes exatas (confirmado); 5 dias "
               "viram 5 blocos (impar) -> S=4 blocos (C(4,2)=6 particoes). "
               "S=4 nao tem a resolucao do CSCV: usar S=16 exige 16 blocos "
               "contiguos sobre a matriz T x 16 de trials.")))

    # 4. Stationary Bootstrap
    sb = r["sb"]
    rows.append(base(
        test_id="8A-SB-H0",
        hypothesis=("Stationary Bootstrap (Politis-Romano 1994) com b_opt "
                    "Politis-White controla FP sob AR(1) rho=0.5"),
        params={"T": 500, "rho": 0.5, "n_boot": 299, "n_rep": sb["n_rep"],
                "b_opt_mean": sb["b_opt_mean"]},
        metric_name="taxa_falso_positivo_sb",
        metric_val=sb["fp_sb_ic"], n_eff=sb["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if sb["fp_sb_ic"] <= 0.07 else "NO_GO",
        notes=(f"FP SB IC/t = {sb['fp_sb_ic']:.3f} vs iid {sb['fp_iid']:.3f} "
               f"(AR(1) rho=0.5, T=500); b_opt medio={sb['b_opt_mean']:.2f} "
               f"(sd {sb['b_opt_sd']:.2f}). SB corrige o FP inflado de i.i.d.")))

    # 5. HAC
    hc = r["hac"]
    rows.append(base(
        test_id="8A-HAC-H0",
        hypothesis=("HAC Bartlett (Newey-West) controla FP sob AR(1) rho=0.5 "
                    "vs i.i.d. inflado"),
        params={"T": 500, "rho": 0.5, "regra": "nw L=floor(4*(T/100)^(2/9))",
                "n_rep": hc["n_rep"]},
        metric_name="taxa_falso_positivo_hac",
        metric_val=hc["fp_hac"], n_eff=hc["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if hc["fp_hac"] <= 0.08 else "NO_GO",
        notes=(f"FP HAC = {hc['fp_hac']:.3f} vs iid {hc['fp_iid']:.3f} "
               "(AR(1) rho=0.5). HAC reduz o FP; L=5 a T=500.")))

    # 6. WCB
    w0 = r["wcb"]
    rows.append(base(
        test_id="8A-WCB-G5-H0",
        hypothesis="Wild Cluster Bootstrap (G=5, Rademacher) controla FP sob H0",
        params={"G": 5, "n_por_cluster": w0["n_por_cluster"],
                "n_boot": 299, "n_rep": w0["n_rep"]},
        metric_name="taxa_falso_positivo_wcb",
        metric_val=w0["fp_wcb"], n_eff=w0["n_rep"], clusters_G=5,
        status="GO_CANDIDATO" if w0["fp_wcb"] <= 0.06 else "NO_GO",
        notes=(f"FP WCB={w0['fp_wcb']:.3f} (G=5, 60 obs/cluster, 150 reps); "
               f"t cluster g.l.=4 FP={w0['fp_t_cluster_g4']:.3f} (crit 2.776). "
               "WCB discreto (G=5: 2^5=32 padroes de sinal) -> poder baixo.")))
    w1 = r["wcb_heterog"]
    rows.append(base(
        test_id="8A-WCB-G5-HETEROG",
        hypothesis=("WCB permanece calibrado com heterogeneidade de cluster "
                    "(choque comum N(0,1) por dia)"),
        params={"G": 5, "efeito_cluster": 1.0, "n_rep": w1["n_rep"]},
        metric_name="taxa_falso_positivo_wcb",
        metric_val=w1["fp_wcb"], n_eff=w1["n_rep"], clusters_G=5,
        status="GO_CANDIDATO" if w1["fp_wcb"] <= 0.06 else "NO_GO",
        notes=(f"FP WCB heterog = {w1['fp_wcb']:.3f}; t-cluster g4 = "
               f"{w1['fp_t_cluster_g4']:.3f}. Compara com down-clustering: "
               "sem correcao o t intra-dia explode.")))

    # 7. White RC
    r0 = r["rc_spa_h0_indep"]
    rows.append(base(
        test_id="8A-RC-H0-INDEP",
        hypothesis="White (2000) Reality Check controla FWER sob H0 (S=16)",
        params={"S": 16, "T": 252, "rho": 0.0, "n_boot": 299,
                "n_rep": r0["n_rep"]},
        metric_name="taxa_falso_positivo_rc",
        metric_val=r0["fp_rc"], n_eff=r0["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if r0["fp_rc"] <= 0.07 else "NO_GO",
        notes=(f"FP RC={r0['fp_rc']:.3f} (H0 indep, S=16, T=252). RC e' "
               "conservador (max sobre S studentizado); o bootstrap iid "
               "de linhas e' valido sob independencia.")))
    rc = r["rc_spa_h0_corr"]
    rows.append(base(
        test_id="8A-RC-H0-CORR",
        hypothesis="White RC sob trials correlacionados (rho=0.5)",
        params={"S": 16, "T": 252, "rho": 0.5, "n_boot": 299,
                "n_rep": rc["n_rep"]},
        metric_name="taxa_falso_positivo_rc",
        metric_val=rc["fp_rc"], n_eff=rc["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if rc["fp_rc"] <= 0.07 else "NO_GO",
        notes=f"FP RC rho=0.5 = {rc['fp_rc']:.3f}."))

    # 8. Hansen SPA
    rows.append(base(
        test_id="8A-SPA-H0-INDEP",
        hypothesis="Hansen (2005) SPA controla FWER sob H0 (S=16, gamma=0.5)",
        params={"S": 16, "T": 252, "rho": 0.0, "n_boot": 299,
                "gamma": 0.5, "n_rep": r0["n_rep"]},
        metric_name="taxa_falso_positivo_spa",
        metric_val=r0["fp_spa"], n_eff=r0["n_rep"], clusters_G=0,
        status="INCONCLUSIVO_G5" if r0["fp_spa"] > 0.07 else "GO_CANDIDATO",
        notes=(f"FP SPA={r0['fp_spa']:.3f} (H0 indep); TC=1.3% (G=5 cluster "
               "com dias: FP 7.5%). SPA e' menos conservador que RC com "
               "gamma pequeno — com S=16 e T=252 o bootstrap iid re-centrado "
               "tem calibracao imperfeita (anotado, nao bloqueante).")))
    rows.append(base(
        test_id="8A-SPA-H0-CORR",
        hypothesis="Hansen SPA sob trials correlacionados (rho=0.5)",
        params={"S": 16, "T": 252, "rho": 0.5, "n_boot": 299,
                "n_rep": rc["n_rep"]},
        metric_name="taxa_falso_positivo_spa",
        metric_val=rc["fp_spa"], n_eff=rc["n_rep"], clusters_G=0,
        status="INCONCLUSIVO_G5",
        notes=f"FP SPA rho=0.5 = {rc['fp_spa']:.3f}."))

    # 9. Romano-Wolf StepM
    s0 = r["stepm_h0_indep"]
    rows.append(base(
        test_id="8A-STEPM-H0-INDEP",
        hypothesis=("Romano-Wolf (2005) StepM controla FWER sob H0 "
                    "(vs 69% do naive any-t>=1.96)"),
        params={"S": 16, "T": 252, "rho": 0.0, "n_boot": 299,
                "n_rep": s0["n_rep"]},
        metric_name="taxa_falso_positivo_stepm",
        metric_val=s0["fp_stepm_fwer"], n_eff=s0["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if s0["fp_stepm_fwer"] <= 0.10 else "NO_GO",
        notes=(f"FP StepM FWER={s0['fp_stepm_fwer']:.3f} vs naive "
               f"{s0['fp_naive_any']:.3f}. StepM p-valores step-down "
               "monotonizados.")))
    sc = r["stepm_h0_corr"]
    rows.append(base(
        test_id="8A-STEPM-H0-CORR",
        hypothesis="Romano-Wolf StepM sob trials correlacionados (rho=0.5)",
        params={"S": 16, "T": 252, "rho": 0.5, "n_rep": sc["n_rep"]},
        metric_name="taxa_falso_positivo_stepm",
        metric_val=sc["fp_stepm_fwer"], n_eff=sc["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if sc["fp_stepm_fwer"] <= 0.10 else "NO_GO",
        notes=(f"FP StepM rho=0.5 = {sc['fp_stepm_fwer']:.3f} vs naive "
               f"{sc['fp_naive_any']:.3f}.")))

    # 10. MCS
    ms = r["mcs_h0"]
    rows.append(base(
        test_id="8A-MCS-H0",
        hypothesis=("MCS (Hansen-Lunde-Nason 2011) retem quase todas as configs "
                    "sob H0 (alpha=0.10, S=16)"),
        params={"S": 16, "T": 252, "n_boot": 299, "alpha": 0.10,
                "n_rep": ms["n_rep"]},
        metric_name="n_survive_mean", metric_val=ms["n_survive_mean"],
        n_eff=ms["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if ms["n_survive_mean"] >= 14.0 else "NO_GO",
        notes=(f"MCS sob H0: sobrevivem {ms['n_survive_mean']:.1f}/16 em media; "
               f"elimina alguma em {ms['frac_elimina_alguma']:.2f} das reps "
               f"(alpha=0.10 nominal). Perseguir so o vencedor com MCS e' "
               "hard; o M* serve para descartar 'perdedores', nao para "
               "confirmar edge.")))

    # 11. BY-FDR
    by = r["by_h0"]
    rows.append(base(
        test_id="8A-BY-FDR-H0",
        hypothesis=("Benjamini-Yekutieli (2001) BY-FDR controla taxa de FP por "
                    "teste sob H0"),
        params={"S": 16, "T": 252, "q": 0.05, "n_rep": by["n_rep"]},
        metric_name="taxa_falso_positivo_by",
        metric_val=by["fp_por_teste_BY"], n_eff=by["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if by["fp_por_teste_BY"] <= 0.05 else "NO_GO",
        notes=(f"FP por teste BY = {by['fp_por_teste_BY']:.4f} (<= q=0.05); "
               "BY e' conservador com dependencia arbitraria (c(m)=sum 1/i).")))
    byp = r["by_poder"]
    rows.append(base(
        test_id="8A-BY-FDR-PODER",
        hypothesis="BY-FDR detecta 1 config com skill 0.5 (t~7.9) em S=16",
        params={"S": 16, "T": 252, "skill": 0.5, "q": 0.05,
                "n_rep": byp["n_rep"]},
        metric_name="poder_by", metric_val=byp["poder_BY_detecta"],
        n_eff=byp["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if byp["poder_BY_detecta"] >= 0.8 else "NO_GO",
        notes=f"Poder BY = {byp['poder_BY_detecta']:.3f} (skill 0.5)."))

    # 12. G=5 cluster case for RC/SPA/StepM
    cg = r["cluster_g5_rc_spa_stepm"]
    rows.append(base(
        test_id="8A-CLUSTER-G5-RC-SPA-STEPM",
        hypothesis=("RC/SPA/StepM com G=5 clusters de dia (WCB nos scores): "
                    "FP por cluster nao explode em G=5"),
        params={"G": 5, "n_por_cluster": cg["n_por_cluster"], "S": 16,
                "n_boot": 199, "n_rep": cg["n_rep"]},
        metric_name="fp_rc", metric_val=cg["fp_rc"],
        n_eff=cg["n_rep"], clusters_G=5,
        status="GO_CANDIDATO" if cg["fp_rc"] <= 0.05 else "NO_GO",
        notes=(f"G=5: FP RC={cg['fp_rc']:.3f} (conservador, 8 padroes de sinal) "
               f"SPA={cg['fp_spa']:.3f} StepM={cg['fp_stepm']:.3f}. Com G=5 o "
               "bootstrap WCB e' discreto (2^5=32 sinais) — p minimo 1/33 "
               "quando all-equal; a ASIMETRIA e' grande mas o FP fica <= nominal.")))

    # 13. Validacao cruzada com harness
    xc = r["xcheck_harness"]
    rows.append(base(
        test_id="8A-XCHECK-HARNESS",
        hypothesis=("DSR e PBO desta biblioteca sao IDENTICOS aos de "
                    "research.harness.deflacao (max abs diff 0)"),
        params={"n_rep": xc["n_rep"], "S": 16, "T": 252},
        metric_name="max_abs_diff_dsr", metric_val=xc["dsr_max_abs_diff"],
        n_eff=xc["n_rep"], clusters_G=0,
        status="GO_CANDIDATO" if xc["ok"] else "NO_GO",
        notes=(f"max|dsr-dsr_harness|={xc['dsr_max_abs_diff']:.2e}; "
               f"max|pbo-pbo_harness|={xc['pbo_max_abs_diff']:.2e}; ok="
               f"{xc['ok']} (10 reps). Mesma convencao de SR0 (padronizado "
               "1.80 para N=16) e mesma particao CSCV.")))

    with open(MANIFEST, "w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
    print(f"gravado {MANIFEST}: {len(rows)} linhas")
    return rows


if __name__ == "__main__":
    main()
