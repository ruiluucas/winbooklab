"""Otimiza stop x alvo x parcial e mede se o resultado e PLATO ou SORTE.

POR QUE ISSO NAO E OTIMIZACAO DE VERDADE (e por que ainda serve)
    O registrado no PLACAR: no quant-lab, grid de k x alvo deu plato e a
    escolha walk-forward rendeu MENOS que a config fixa (+39,9R vs +79,1R).
    Entao otimizar parametro e receita para resultado que nao sobrevive.

    O que este script faz e DIFERENTE: ele nao procura o melhor numero. Ele
    mede se existe REGIAO estavel — e se o resultado sobrevive a (a) remover o
    pior dia, (b) bootstrap, (c) mudar 1 parametro em cada direcao.

    A pergunta nao e "qual a melhor config". E "existe superficie estavel?"

ESTATISTICA
    Para cada config: pts/op, IC95% por bootstrap de TRADES e por bootstrap de
    DIAS (o conservador, porque trades dentro do dia sao correlacionados).
    Reporta P(resultado > 0).
"""
import json
import sys
from pathlib import Path

import numpy as np

CUSTO = 0.8
RNG = np.random.default_rng(42)


def sim_trade(t, alvo, stop, parcial=None, fracao=0.0):
    """Pts liquidos. parcial: nivel onde sai `fracao` da posicao."""
    mfe, mae = t["mfe_pts"], t["mae_pts"]
    fav = t.get("mfe_antes_da_mae")

    tocou_alvo = mfe >= alvo
    tocou_stop = mae >= stop
    tocou_parc = parcial is not None and mfe >= parcial

    pts = 0.0
    if tocou_parc:
        pts += parcial * fracao
    resto = 1.0 - fracao if tocou_parc else 1.0

    if tocou_alvo and tocou_stop:
        pts += (alvo if fav else -stop) * resto
    elif tocou_alvo:
        pts += alvo * resto
    elif tocou_stop:
        pts += -stop * resto
    else:
        pts += t["pts_final_mid"] * resto

    return pts - CUSTO


def avalia(trades, alvo, stop, parcial, fracao):
    r = [sim_trade(t, alvo, stop, parcial, fracao) for t in trades]
    return np.array(r)


def bootstrap_trades(r, n=5000):
    if len(r) == 0:
        return 0, 0, 0
    med = [r[RNG.integers(0, len(r), len(r))].mean() for _ in range(n)]
    med = np.array(med)
    return float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5)), \
        float(np.mean(med > 0) * 100)


def bootstrap_dias(trades, alvo, stop, parcial, fracao, n=5000):
    """Reamostra DIAS, nao trades — captura correlacao intradiaria."""
    por_dia = {}
    for t in trades:
        por_dia.setdefault(t["sessao_id"], []).append(
            sim_trade(t, alvo, stop, parcial, fracao))
    dias = [np.array(v) for v in por_dia.values()]
    if len(dias) < 2:
        return 0, 0, 0
    med = []
    for _ in range(n):
        idx = RNG.integers(0, len(dias), len(dias))
        # concatena todos os trades dos dias sorteados
        todos = np.concatenate([dias[i] for i in idx])
        med.append(todos.mean())
    med = np.array(med)
    return float(np.percentile(med, 2.5)), float(np.percentile(med, 97.5)), \
        float(np.mean(med > 0) * 100)


def main():
    linhas = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
    base = json.loads(Path("/home/rui/Projetos/winbooklab/research/base/a9_validos.json").read_text())
    chave = {(t["sessao_id"], t["ordem_na_sessao"]) for t in base["trades"]}
    v = [l for l in linhas if (l["sessao_id"], l["ordem_na_sessao"]) in chave]

    print(f"{len(v)} trades · {len({t['sessao_id'] for t in v})} dias\n")

    ALVOS = [90, 110, 130, 150]
    STOPS = [40, 50, 60, 75, 90]
    PARCIAIS = [None, 30, 40, 50]

    grade = {}
    print("=== varredura: alvo x stop x parcial (pts/op) ===")
    for par in PARCIAIS:
        print(f"\n--- parcial {par if par else 'nenhuma'} (50%) ---")
        print(f"{'alvo\\stop':>9}" + "".join(f"{s:>8}" for s in STOPS))
        for a in ALVOS:
            linha = []
            for s in STOPS:
                r = avalia(v, a, s, par, 0.5 if par else 0.0)
                ppo = r.mean()
                grade[f"{a}_{s}_{par}"] = {
                    "alvo": a, "stop": s, "parcial": par,
                    "pts_op": float(ppo), "total": float(r.sum()),
                    "n": len(r),
                }
                linha.append(f"{ppo:>+8.1f}")
            print(f"{a:>9}" + "".join(linha))

    # ---- a melhor config: sobrevive? ----
    melhor = max(grade.values(), key=lambda g: g["pts_op"])
    a, s, p = melhor["alvo"], melhor["stop"], melhor["parcial"]
    print(f"\n=== melhor da grade: alvo {a} / stop {s} / parcial {p} "
          f"= {melhor['pts_op']:+.2f} pts/op ===")

    r = avalia(v, a, s, p, 0.5 if p else 0.0)
    lo, hi, prob = bootstrap_trades(r)
    print(f"bootstrap TRADES: IC95 [{lo:+.2f}; {hi:+.2f}] · P(>0)={prob:.0f}%")

    lo_d, hi_d, prob_d = bootstrap_dias(v, a, s, p, 0.5 if p else 0.0)
    print(f"bootstrap DIAS  : IC95 [{lo_d:+.2f}; {hi_d:+.2f}] · P(>0)={prob_d:.0f}%")

    # ---- robustez: vizinhos ----
    print("\n=== vizinhos (o efeito sobrevive a mexer 1 parametro?) ===")
    for da in (-20, 0, 20):
        linhas_v = []
        for ds in (-10, 0, 10):
            aa, ss = a + da, s + ds
            if aa < 60 or ss < 30:
                continue
            rr = avalia(v, aa, ss, p, 0.5 if p else 0.0)
            linhas_v.append(f"alvo{aa:>4}/stop{ss:>3}: {rr.mean():+6.2f}")
        print("  " + " | ".join(linhas_v))

    # ---- sem o pior dia ----
    pior = min({d: sum(t["pontos_liquidos"] for t in v if t["sessao_id"] == d)
                for d in {t["sessao_id"] for t in v}}.items(), key=lambda kv: kv[1])
    sem = [t for t in v if t["sessao_id"] != pior[0]]
    rr = avalia(sem, a, s, p, 0.5 if p else 0.0)
    print(f"\nsem o pior dia ({pior[0]}, {pior[1]:+.0f} pts): "
          f"{rr.mean():+.2f} pts/op em {len(sem)} trades")

    Path("/tmp/otim.json").write_text(json.dumps({
        "grade": grade, "melhor": melhor,
        "boot_trades": [lo, hi, prob], "boot_dias": [lo_d, hi_d, prob_d],
        "sem_pior": {"dia": pior[0], "pts_op": float(rr.mean()), "n": len(sem)},
        "alvos": ALVOS, "stops": STOPS, "parciais": PARCIAIS,
        "trades_sim": {t["sessao_id"]: float(sim_trade(t, a, s, p, 0.5 if p else 0.0))
                       for t in v},
    }, indent=1))
    print("\n/tmp/otim.json")


if __name__ == "__main__":
    main()
