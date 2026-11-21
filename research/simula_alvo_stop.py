"""Simula alvo x stop usando MAE/MFE reais — sem inventar caminho.

O PROBLEMA QUE ISSO RESOLVE
    Antes eu so sabia o resultado final de cada trade. Mudar alvo/stop exigiria
    saber se o preco passou de +130 antes de tocar -50. Agora cada trade tem
    `mae_pts` (pior excursao adversa) e `mfe_pts` (melhor favoravel), mais
    `mfe_antes_da_mae`.

A REGRA QUE IMPEDE FABRICAR ALPHA
    Nem sempre da para saber qual veio primeiro (granularidade de ~100 ms). O
    campo `mfe_antes_da_mae` diz se o favoravel veio antes. A regra:

      - mfe_antes_da_mae == True  -> o MFE aconteceu primeiro, entao um alvo
        menor que o MFE TERIA sido atingido. Simulacao confiavel.
      - mfe_antes_da_mae == False -> o MAE veio primeiro. Se o stop novo for
        MENOR que o MAE, o trade morre no stop ANTES de chegar no alvo; o MFE
        nao conta.
      - Ambos batidos no mesmo snapshot -> desempate para o PIOR (a favor do
        stop), porque assumir o melhor seria fabricar alpha.

CUSTO
    O mesmo do harness: 0,15 pts/lado + 0,5 de slippage = 0,8 pts arredondado
    para o custo por contrato ja usado no runner.
"""
import json
import sys
from pathlib import Path

CUSTO = 0.8     # pts por round trip (0,15*2 + 0,5)


def simula(trades, alvo, stop):
    """Resultado em pts liquidos para um par (alvo, stop)."""
    out = []
    for t in trades:
        mfe = t["mfe_pts"]
        mae = t["mae_pts"]
        fav_primeiro = t.get("mfe_antes_da_mae")

        toca_alvo = mfe >= alvo
        toca_stop = mae >= stop

        if toca_alvo and toca_stop:
            # os dois foram atingidos: decide pela ordem
            if fav_primeiro:
                r = alvo - CUSTO
                motivo = "alvo"
            else:
                r = -stop - CUSTO
                motivo = "stop"
        elif toca_alvo:
            r = alvo - CUSTO
            motivo = "alvo"
        elif toca_stop:
            r = -stop - CUSTO
            motivo = "stop"
        else:
            # nao bateu nenhum: sai no fim, pelo resultado real do mid
            r = t["pts_final_mid"] - CUSTO
            motivo = "fim"
        out.append({**t, "sim_pts": r, "sim_motivo": motivo})
    return out


def main():
    linhas = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
    base = json.loads(Path("/home/rui/Projetos/winbooklab/research/base/a9_validos.json").read_text())
    chave = {(t["sessao_id"], t["ordem_na_sessao"]) for t in base["trades"]}
    v = [l for l in linhas if (l["sessao_id"], l["ordem_na_sessao"]) in chave]

    ALVOS = [60, 75, 90, 110, 130, 150]
    STOPS = [40, 50, 60, 75, 90]

    print(f"{len(v)} trades · regra: desempate a favor do STOP\n")
    print(f"{'alvo\\stop':>10}" + "".join(f"{s:>10}" for s in STOPS))
    print("-" * (10 + 10 * len(STOPS)))

    grade = {}
    for a in ALVOS:
        linha = []
        for s in STOPS:
            r = simula(v, a, s)
            total = sum(x["sim_pts"] for x in r)
            ppo = total / len(r)
            grade[(a, s)] = {"total": total, "pts_op": ppo,
                             "acerto": 100 * sum(1 for x in r if x["sim_pts"] > 0) / len(r),
                             "alvo": sum(1 for x in r if x["sim_motivo"] == "alvo"),
                             "stop": sum(1 for x in r if x["sim_motivo"] == "stop"),
                             "fim": sum(1 for x in r if x["sim_motivo"] == "fim")}
            linha.append(f"{ppo:+9.1f}")
        print(f"{a:>10}" + "".join(linha))

    print("\n((( numero = pts/op liquidos )))")

    # baseline real
    real = sum(t["pontos_liquidos"] for t in v) / len(v)
    print(f"\nbaseline real (alvo p60/stop p30 dinamicos): {real:+.2f} pts/op")

    melhor = max(grade.items(), key=lambda kv: kv[1]["pts_op"])
    print(f"melhor da grade: alvo {melhor[0][0]} / stop {melhor[0][1]} -> "
          f"{melhor[1]['pts_op']:+.2f} pts/op ({melhor[1]['total']:+.0f} pts)")

    # ---- teste de robustez: a melhor celula sobrevive sem 18/11? ----
    sem18 = [t for t in v if t["sessao_id"] != "2026-11-18"]
    r18 = simula(sem18, melhor[0][0], melhor[0][1])
    print(f"\nmesma celula SEM 18/11: {sum(x['sim_pts'] for x in r18)/len(r18):+.2f} pts/op "
          f"({len(r18)} trades)")

    saida = Path("/tmp/grade.json")
    saida.write_text(json.dumps({
        "alvos": ALVOS, "stops": STOPS,
        "grade": {f"{a}_{s}": g for (a, s), g in grade.items()},
        "baseline_pts_op": real,
        "melhor": {"alvo": melhor[0][0], "stop": melhor[0][1], **melhor[1]},
        "trades": simula(v, melhor[0][0], melhor[0][1]),
    }, indent=1))
    print(f"\nescrito {saida}")


if __name__ == "__main__":
    main()
