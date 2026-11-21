"""etapa7_stop_velocidade.py — stop por velocidade de invalidação.

HIPÓTESE (do Rui, 20/11):
    "Essa estratégia de acumulação e absorção precisa seguir um fluxo que mostre
     que está indo na direção certa. Se o preço teve força pra ir na direção
     contrária, a análise já estava incorreta."

    Ou seja: o stop fixo só confirma a perda. Um stop por velocidade sai
    enquanto a leitura ainda está sendo invalidada — e a invalidação É a
    informação, não o preço de stop.

SEM LOOK-AHEAD
    O gatilho é avaliado em cada segundo DURANTE a posição, olhando só para
    trás: "do instante t-Y até agora, o preço andou X pts contra a posição?".
    Em nenhum momento o código consulta quando o stop fixo seria tocado, nem
    o futuro. A comparação com o stop fixo é feita DEPOIS, só para medir.

DEFINIÇÕES CONGELADAS ANTES DE RODAR
    Janela Y = 3 s (medido: 93% dos stops têm queda >10 pts nos 3 s anteriores)
    Threshold X: varredura de 10 a 40 pts, TODOS reportados. Nenhum escolhido
    como "o melhor" — a escolha fica para depois de ver a curva inteira.

SAÍDA POR VELOCIDADE
    Sai no mid do instante em que o gatilho dispara. Não modela slippage além
    do CUSTO já existente no A9 (7,5 pts/round trip), porque a ordem de
    "saída a mercado" já é o próprio CUSTO.

COMO LÊ O RESULTADO
    - `salvos`: trades que no stop fixo perdiam e aqui saem com perda menor
    - `perdidos`: trades que iam ao alvo e aqui são cortados antes
    - liquido = ganho nos salvos - perda nos perdidos

USO
    WBL_RESEARCH_DSN=... env -u PYTHONPATH python research/etapa7_stop_velocidade.py
"""
import argparse
import glob
import json
import os
import statistics
import sys
from datetime import datetime

CUSTO = 7.5  # igual ao A9: pts por round trip
JANELA_S = 3
THRESHOLDS = [10, 15, 20, 25, 30, 40]


def carrega():
    """Trades reancorados + série de mids por segundo, por dia."""
    dias = {}
    for idx_path in sorted(glob.glob(
            os.path.join(os.path.dirname(__file__), "..", "app", "data", "replay",
                         "2026111*", "indice.json"))):
        dia_dir = os.path.dirname(idx_path)
        idx = json.load(open(idx_path))
        mids = {}
        for b in idx["blocos"]:
            try:
                for c in json.load(open(os.path.join(dia_dir, b["arquivo"]))):
                    if c.get("mid") is not None:
                        mids[int(c["ts"])] = float(c["mid"])
            except Exception:
                pass
        trades = [t for t in idx["trades"] if t.get("reancorado")]
        dias[idx["dia"]] = {"mids": mids, "trades": trades}
    return dias


def mid_em(mids, seg):
    """Mid no segundo, com tolerância de ±2 s (buraco de captura)."""
    for k in (seg, seg - 1, seg + 1, seg - 2, seg + 2):
        if k in mids:
            return mids[k]
    return None


def simula(t, mids, thr, janela=JANELA_S):
    """Percorre a posição segundo a segundo, só para a frente.

    Retorna (motivo, pts_bruto, segundos). `motivo` é 'vel' ou 'fixo'.
    """
    d = 1 if t["direcao"] > 0 else -1
    e = t["entrada"]
    risco = t.get("risco_pts") or 0
    stop_preco = e - d * risco
    seg_e = int(datetime.fromisoformat(t["ts_entrada"]).timestamp())
    seg_s = int(datetime.fromisoformat(t["ts_saida"]).timestamp())

    for seg in range(seg_e, seg_s + 1):
        m = mid_em(mids, seg)
        if m is None:
            continue
        av = (m - e) * d            # avanço a favor
        # 1) stop fixo seria tocado neste segundo?
        if risco > 0 and av <= -risco:
            return "fixo", -risco, seg - seg_e
        # 2) gatilho de velocidade: janela para TRÁS
        if seg - janela >= seg_e:
            m_ant = mid_em(mids, seg - janela)
            if m_ant is not None:
                contra = (m_ant - m) * d      # positivo = andou contra
                if contra >= thr:
                    return "vel", av, seg - seg_e
    # não bateu nada: usa o resultado real (alvo ou saída do A9)
    d_pts = (t["saida"] - e) * d
    return "fixo", d_pts, seg_s - seg_e


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default="/tmp/etapa7.json")
    a = ap.parse_args()

    dias = carrega()
    total_tr = sum(len(v["trades"]) for v in dias.values())
    print(f"dias: {list(dias)} · trades reancorados: {total_tr}\n")

    out = {"dias": {}, "varredura": {}}
    for dia, v in dias.items():
        mids, trades = v["mids"], v["trades"]
        base = []
        for t in trades:
            d = 1 if t["direcao"] > 0 else -1
            bruto = (t["saida"] - t["entrada"]) * d
            base.append(bruto - CUSTO)
        out["dias"][dia] = {
            "n": len(trades),
            "base_pts": round(sum(base), 1),
            "base_pts_op": round(statistics.mean(base), 2) if base else None,
        }

    print(f"{'thr':>4} {'n_saidas_vel':>13} {'pts':>9} {'pts/op':>8} "
          f"{'salvos':>7} {'perdidos':>9} {'liquido':>9}")
    print("-" * 66)

    for thr in THRESHOLDS:
        tot = 0.0
        n_vel = 0
        salvos = perdidos = 0
        delta_salvo = 0.0
        delta_perdido = 0.0
        for dia, v in dias.items():
            for t in v["trades"]:
                motivo, bruto_vel, _ = simula(t, v["mids"], thr)
                d = 1 if t["direcao"] > 0 else -1
                bruto_fixo = (t["saida"] - t["entrada"]) * d
                if motivo == "vel":
                    n_vel += 1
                    tot += bruto_vel - CUSTO
                    dif = (bruto_vel - CUSTO) - (bruto_fixo - CUSTO)
                    if bruto_fixo < 0 and dif > 0:
                        salvos += 1
                        delta_salvo += dif
                    elif bruto_fixo >= 0 and dif < 0:
                        perdidos += 1
                        delta_perdido += dif
                else:
                    tot += bruto_fixo - CUSTO
        n = total_tr
        print(f"{thr:>4} {n_vel:>13} {tot:>9.1f} {tot/n:>8.2f} "
              f"{salvos:>7} {perdidos:>9} {delta_salvo + delta_perdido:>9.1f}")
        out["varredura"][str(thr)] = {
            "n_saidas_velocidade": n_vel, "pts": round(tot, 1),
            "pts_op": round(tot / n, 2), "salvos": salvos, "perdidos": perdidos,
            "delta_salvos": round(delta_salvo, 1),
            "delta_perdidos": round(delta_perdido, 1),
            "liquido": round(delta_salvo + delta_perdido, 1),
        }

    base_tot = sum(v["base_pts"] for v in out["dias"].values())
    print("-" * 66)
    print(f"{'base':>4} {'':>13} {base_tot:>9.1f} {base_tot/total_tr:>8.2f}")

    print("\nPor dia (threshold 20 pts / 3 s):")
    for dia, v in dias.items():
        for thr in (20,):
            tot = 0.0
            nv = 0
            for t in v["trades"]:
                motivo, bruto_vel, _ = simula(t, v["mids"], thr)
                d = 1 if t["direcao"] > 0 else -1
                bf = (t["saida"] - t["entrada"]) * d
                if motivo == "vel":
                    nv += 1
                    tot += bruto_vel - CUSTO
                else:
                    tot += bf - CUSTO
            bp = out["dias"][dia]["base_pts"]
            print(f"  {dia} (thr {thr}): {tot:>8.1f} pts em {len(v['trades'])} "
                  f"({tot/len(v['trades']):>6.2f}/op) · {nv} saídas por velocidade "
                  f"| base {bp:>7.1f}")

    json.dump(out, open(a.saida, "w"), indent=1)
    print(f"\n{a.saida}")


if __name__ == "__main__":
    main()
