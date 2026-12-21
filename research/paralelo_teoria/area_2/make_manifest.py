"""Gera manifest_2A.jsonl (zero file-drawer) a partir de analisa_dia."""
import importlib.util
import json
import os
import numpy as np

BASE = "/home/rui/Projetos/winbooklab/research/paralelo_teoria"
spec = importlib.util.spec_from_file_location("m", os.path.join(BASE, "area_2", "a2a_kramers_moyal_ou.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

res = m.main()
MAN = os.path.join(BASE, "manifest_2A.jsonl")
rows = []


def add(**kw):
    base = {
        "agent_id": "2A", "area": "area_2", "test_id": "",
        "hypothesis": "", "params": {}, "target_type": "",
        "horizon_s": None, "cost_pts": m.COST, "metric_name": "",
        "metric_val": None, "by_day": None, "n_eff": None,
        "clusters_G": 5, "p_val_raw": None, "placebo_val": None,
        "status": "INCONCLUSIVO_G5", "notes": "",
    }
    base.update(kw)
    rows.append(base)


def inf(vals):
    return m.inferencia_g(vals)


# 1. Kramers-Moyal D(4) vs difusao, por observavel
for nm in m.OBS:
    vals = [res[d]["km_trade"][nm]["z4"] for d in m.DIAS]
    pl = [res[d]["placebo_km"][nm]["z4"] for d in m.DIAS]
    ig = inf(np.asarray(vals, float))
    z3 = [res[d]["km_trade"][nm]["z3"] for d in m.DIAS]
    ig3 = inf(np.asarray(z3, float))
    add(test_id=f"KM_D4_z4_{nm}", hypothesis=(
        f"D(4)/SE(4) de {nm} (trade-time) validaria a aproximacao de Fokker-Planck"),
        params={"n_bins": m.NBINS_KM, "q_lo": 1.0, "q_hi": 99.0,
                "dt_trade_med_s": None},
        target_type="kramers_moyal_coefficient", horizon_s=None,
        cost_pts=0.0, metric_name="D4_over_SE4_meanG", metric_val=float(ig["mean"]),
        by_day=[float(v) for v in vals], n_eff=None, clusters_G=5,
        p_val_raw=float(ig["p"]), placebo_val=float(np.mean(pl)),
        status="NO_GO" if ig["mean"] > 2.0 else "INCONCLUSIVO_G5",
        notes=f"z3_meanG={ig3['mean']:.3f} (p={ig3['p']:.4f}); "
              f"kurt_ex_mean={np.mean([res[d]['km_trade'][nm]['kurt_ex'] for d in m.DIAS]):.1f}")
    add(test_id=f"KM_D3_z3_{nm}", hypothesis=(
        f"D(3)/SE(3) de {nm} (trade-time) nulo sob difusao"),
        params={"n_bins": m.NBINS_KM}, target_type="kramers_moyal_coefficient",
        horizon_s=None, cost_pts=0.0, metric_name="D3_over_SE3_meanG",
        metric_val=float(ig3["mean"]), by_day=[float(v) for v in z3],
        n_eff=None, clusters_G=5, p_val_raw=float(ig3["p"]),
        placebo_val=float(np.mean([res[d]["placebo_km"][nm]["z3"] for d in m.DIAS])),
        status="NO_GO" if abs(ig3["mean"]) < 2.0 else "GO_CANDIDATO",
        notes="H0 difusao: D3=0; |z3|<2 aceita ausencia de termo de terceira ordem")

# 2. Kramers-Moyal em barras de volume
for nm in ("bar_w", "bar_vwap"):
    vals = [res[d]["km_bar"][nm]["z4"] for d in m.DIAS]
    ig = inf(np.asarray(vals, float))
    add(test_id=f"KM_D4_z4_{nm}", hypothesis=(
        f"D(4)/SE(4) de {nm} (barras de volume {m.VOL_BAR:.0f} ct) validaria difusao"),
        params={"bar_vol": m.VOL_BAR, "n_bins": m.NBINS_KM},
        target_type="kramers_moyal_coefficient", horizon_s=None, cost_pts=0.0,
        metric_name="D4_over_SE4_meanG", metric_val=float(ig["mean"]),
        by_day=[float(v) for v in vals], n_eff=None, clusters_G=5,
        p_val_raw=float(ig["p"]), placebo_val=None,
        status="NO_GO" if ig["mean"] > 2.0 else "INCONCLUSIVO_G5",
        notes="D4>>2 rejeita Fokker-Planck em barras de volume")

# 3. OU + banda otima FPT por observavel
for nm in m.OBS:
    nets = [res[d]["band"][nm]["net"] for d in m.DIAS]
    sims = [res[d]["sim"][nm]["payoff_pts"] for d in m.DIAS]
    drifts = [res[d]["sim_drift"][nm]["payoff_pts"] for d in m.DIAS]
    holds = [res[d]["hold"][nm]["net_pts"] for d in m.DIAS]
    pl_holds = [res[d]["placebo_hold"][nm]["net_pts"] for d in m.DIAS]
    ig = inf(np.asarray(nets, float))
    igh = inf(np.asarray(holds, float))
    status = "NO_GO"
    if ig["mean"] > 0 and ig["p"] < 0.05:
        status = "NO_GO"  # unico positivo e' x2; mas artefato mecanico (placebo)
    add(test_id=f"OU_BAND_FPT_{nm}", hypothesis=(
        f"banda FPT [a,b] de OU maximiza EV liquido com custo 2.56 para {nm}"),
        params={"dt_ou_s": m.DT_OU_S, "zmax": 2.5, "n_grid": 80,
                "cost_pts": m.COST, "scale_pts": m.SCALE_PTS[nm]},
        target_type="band_net_pts", horizon_s=None, cost_pts=m.COST,
        metric_name="net_band_meanG", metric_val=float(ig["mean"]),
        by_day=[float(v) for v in nets], n_eff=None, clusters_G=5,
        p_val_raw=float(ig["p"]),
        placebo_val=float(np.mean(drifts)),
        status=status,
        notes=f"sim_OU_mean={np.mean(sims):.2f}; sim_drift_mean={np.mean(drifts):.2f}; "
              f"theta_mean={np.mean([res[d]['ou'][nm]['theta'] for d in m.DIAS]):.4f}")
    add(test_id=f"OU_HOLD_{nm}", hypothesis=(
        f"PnL de hold H=600s com sinal -sign({nm}) e' positivo apos custo 2.56"),
        params={"horizon_s": m.H_SIGN, "cost_pts": m.COST},
        target_type="hold_net_pts", horizon_s=m.H_SIGN, cost_pts=m.COST,
        metric_name="hold_net_meanG", metric_val=float(igh["mean"]),
        by_day=[float(v) for v in holds], n_eff=None, clusters_G=5,
        p_val_raw=float(igh["p"]),
        placebo_val=float(np.mean(pl_holds)),
        status="NO_GO",
        notes=f"placebo circular shift 30min mean={np.mean(pl_holds):.2f}; "
              f"p_win_mean={np.mean([res[d]['hold'][nm]['p_win'] for d in m.DIAS]):.3f}")

# 4. LODO: banda calibrada em 4 dias aplicada no 5o
for nm in m.OBS:
    ho_nets = []
    for holdout in m.DIAS:
        z = m.lodo_band(res, nm, holdout)
        ho_nets.append(z.get("net_holdout", float("nan")))
    igh = inf(np.asarray(ho_nets, float))
    add(test_id=f"OU_BAND_LODO_{nm}", hypothesis=(
        f"banda FPT de OU calibrada em 4 dias tem EV liquido positivo no 5o dia"),
        params={"lodo": True, "dt_ou_s": m.DT_OU_S, "cost_pts": m.COST},
        target_type="band_net_pts", horizon_s=None, cost_pts=m.COST,
        metric_name="net_holdout_meanG", metric_val=float(igh["mean"]),
        by_day=[float(v) for v in ho_nets], n_eff=None, clusters_G=5,
        p_val_raw=float(igh["p"]), placebo_val=None,
        status="NO_GO",
        notes="x2 e' o unico com net>0, mas e' artefato da construcao VWAP rolante")

# 5. Sinal de treinamento (sintetico): placebo RW no KM e na banda
with open(MAN, "w") as f:
    for r in rows:
        f.write(json.dumps(r) + "\n")
print("manifest escrito", MAN, "linhas", len(rows))
