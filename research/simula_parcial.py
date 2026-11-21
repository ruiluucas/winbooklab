"""Simula PARCIAL com MAE/MFE — versao corrigida e testada.

O QUE A VERSAO ANTERIOR ERRAVA
    1. O parametro `hipotese` existia e nunca era usado: otimista e pessimista
       davam identico, o que esconde o problema em vez de mostra-lo.
    2. A conta da parcial nao descontava o custo da saida parcial.
    3. Mais grave: com mais fracao na parcial o resultado SUBIA — impossivel,
       porque a parcial corta o ganho de quem chega no alvo cheio.

A CONTA CERTA
    Posicao de 1 lote logico dividida em duas:
      fracao  sai em `alvo_parcial`
      resto   sai em `alvo_final` OU `-stop` OU no fim

    Cada saida paga CUSTO proporcional ao tanto que saiu. Total do custo = CUSTO
    uma vez, nao duas: o round trip e por contrato, e a soma das fracoes e 1.

O MAE/MFE NAO DIZ A ORDEM (exceto mfe_antes_da_mae)
    Se o trade tocou parcial E stop, nao se sabe se o stop veio antes ou depois
    da parcial. As duas contas:
      PESSIMISTA: stop veio antes -> a parcial nunca aconteceu
      OTIMISTA  : parcial veio antes -> saiu a fracao, o resto morreu no stop
    A verdade esta entre as duas. Reportar so uma e mentir.
"""
import json
import sys
from pathlib import Path

CUSTO = 0.8     # pts por contrato, round trip completo


def simula_trade(t, alvo_parcial, fracao, alvo_final, stop, pessimista=True):
    """Pts liquidos de UM trade com parcial. Fracoes somam 1."""
    mfe, mae = t["mfe_pts"], t["mae_pts"]
    fav_primeiro = t.get("mfe_antes_da_mae")

    tocou_parcial = mfe >= alvo_parcial
    tocou_alvo = mfe >= alvo_final
    tocou_stop = mae >= stop

    resto = 1.0 - fracao

    # ---- ordem entre parcial e stop ----
    if tocou_parcial and tocou_stop and not tocou_alvo:
        # parcial e stop, sem alvo: quem veio primeiro?
        if fav_primeiro:
            parcial_valida = True            # favoravel primeiro: parcial saiu
        else:
            parcial_valida = not pessimista   # pessimista: stop matou antes
    else:
        parcial_valida = tocou_parcial

    pts = 0.0

    # ---- parte 1: parcial ----
    if parcial_valida:
        pts += alvo_parcial * fracao

    # ---- parte 2: o restante ----
    # A FRACAO QUE SOBRA TEM QUE REFLETIR A REALIDADE. Se a parcial nao
    # aconteceu (preco nunca chegou la), a posicao INTEIRA segue para o
    # desfecho — nao metade dela. Usar `resto` fixo fazia o trade que morreu
    # no stop sem nunca ter andado a favor registrar so metade do prejuizo.
    # Medido: trade MFE=0/MAE=75 dava -38,3 em vez de -75,8.
    resto_efetivo = resto if parcial_valida else 1.0

    if tocou_alvo and tocou_stop:
        if fav_primeiro:
            pts += alvo_final * resto_efetivo
        else:
            pts += -stop * resto_efetivo
    elif tocou_alvo:
        pts += alvo_final * resto_efetivo
    elif tocou_stop:
        pts += -stop * resto_efetivo
    else:
        pts += t["pts_final_mid"] * resto_efetivo

    # ---- custo: uma vez por contrato, nao por saida ----
    pts -= CUSTO
    return pts


def simula(trades, alvo_parcial, fracao, alvo_final, stop, pessimista=True):
    return [simula_trade(t, alvo_parcial, fracao, alvo_final, stop, pessimista)
            for t in trades]


def sem_parcial(trades, alvo_final, stop):
    """Referencia: sem parcial nenhuma."""
    out = []
    for t in trades:
        mfe, mae = t["mfe_pts"], t["mae_pts"]
        fav = t.get("mfe_antes_da_mae")
        ta, ts = mfe >= alvo_final, mae >= stop
        if ta and ts:
            r = alvo_final if fav else -stop
        elif ta:
            r = alvo_final
        elif ts:
            r = -stop
        else:
            r = t["pts_final_mid"]
        out.append(r - CUSTO)
    return out


def main():
    linhas = [json.loads(l) for l in open(sys.argv[1]) if l.strip()]
    base = json.loads(Path("/home/rui/Projetos/winbooklab/research/base/a9_validos.json").read_text())
    chave = {(t["sessao_id"], t["ordem_na_sessao"]) for t in base["trades"]}
    v = [l for l in linhas if (l["sessao_id"], l["ordem_na_sessao"]) in chave]

    real = sum(t["pontos_liquidos"] for t in v) / len(v)
    print(f"{len(v)} trades · baseline real {real:+.2f} pts/op\n")

    # ---- SANIDADE: sem parcial tem de bater com a referencia ----
    print("=== teste de sanidade (sem parcial, deve bater com a grade) ===")
    for a, s in ((110, 50), (90, 50)):
        r = sem_parcial(v, a, s)
        print(f"  alvo {a}/stop {s}: {sum(r)/len(r):+.2f} pts/op")

    print("\n=== parcial 50%, resto alvo 110 / stop 75 ===")
    print(f"{'parcial':>8} {'pessim.':>9} {'otim.':>9} {'media':>9} {'n_tocou':>8}")
    for p in (20, 25, 30, 35, 40, 50, 60):
        pe = simula(v, p, 0.5, 110, 75, pessimista=True)
        ot = simula(v, p, 0.5, 110, 75, pessimista=False)
        n = sum(1 for x in v if x["mfe_pts"] >= p)
        print(f"{p:>8} {sum(pe)/len(pe):>+9.2f} {sum(ot)/len(ot):>+9.2f} "
              f"{(sum(pe)+sum(ot))/(2*len(pe)):>+9.2f} {n:>8}")

    print("\n=== fracao da parcial (alvo parcial 30, resto 110/75) ===")
    print(f"{'fracao':>8} {'pessim.':>9} {'otim.':>9}")
    for f in (0.25, 0.333, 0.5, 0.667):
        pe = simula(v, 30, f, 110, 75, pessimista=True)
        ot = simula(v, 30, f, 110, 75, pessimista=False)
        print(f"{f:>8.3f} {sum(pe)/len(pe):>+9.2f} {sum(ot)/len(ot):>+9.2f}")

    # ---- o numero que interessa: quantos stops seriam salvos ----
    print("\n=== quantos STOPS seriam salvos pela parcial (30 pts) ===")
    stops = [t for t in v if "stop" in t["motivo"]]
    salvos = [t for t in stops if t["mfe_pts"] >= 30 and t["mfe_antes_da_mae"]]
    print(f"  stops totais: {len(stops)}")
    print(f"  andaram +30 a favor ANTES de morrer: {len(salvos)} "
          f"({100*len(salvos)/len(stops):.0f}%)")
    print(f"  ganho da parcial nesses: {sum(30*0.5 for _ in salvos):.0f} pts "
          f"(metade de 30 em cada)")

    Path("/tmp/parcial.json").write_text(json.dumps({
        "baseline": real,
        "stops_salvos": len(salvos), "stops_total": len(stops),
        "curvas": {
            str(p): {
                "pessimista": sum(simula(v, p, 0.5, 110, 75, True)) / len(v),
                "otimista": sum(simula(v, p, 0.5, 110, 75, False)) / len(v),
                "n": sum(1 for x in v if x["mfe_pts"] >= p),
            } for p in (20, 25, 30, 35, 40, 50, 60)
        },
        "fracoes": {
            str(f): {
                "pessimista": sum(simula(v, 30, f, 110, 75, True)) / len(v),
                "otimista": sum(simula(v, 30, f, 110, 75, False)) / len(v),
            } for f in (0.25, 1/3, 0.5, 2/3)
        },
        "sem_parcial": {f"{a}/{s}": sum(sem_parcial(v, a, s)) / len(v)
                        for a, s in ((110, 75), (110, 50), (90, 50))},
    }, indent=1))
    print("\n/tmp/parcial.json")


if __name__ == "__main__":
    main()
