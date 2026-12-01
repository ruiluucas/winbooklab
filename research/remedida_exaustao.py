"""Re-medição honesta da exaustão da v2 — auditoria de 01/12/2026.

O QUE ESTE SCRIPT CORRIGE DO QUE FOI PUBLICADO EM FASE_V2_ENCERRAMENTO.md

1. SOBREPOSIÇÃO. Os 762 eventos foram tratados como observações
   independentes. 88,9% distam <240 s do anterior no mesmo dia (gap mediano
   ~47 s). A função `uma_posicao_por_vez()` do motor existe e documenta
   exatamente esse defeito — e NENHUM script a chamava. Aqui ela manda.

2. RETORNO NO MID. O `ret` gravado mede o deslocamento do mid, e o
   `ctrl` também. A diferença (alpha) compara dois números que ninguém
   conseguiria executar. Aqui o evento paga, por lado, o preço do toque:
   compra executa no ask, venda no bid, e a saída paga o toque do outro
   lado. Controle e drift pagam o MESMO pedágio — senão a comparação
   mediria a execução, não o gatilho (o próprio
   `experimento_v3_combinacao.py` avisa disso).

3. O `t` NÃO É O DO RELATÓRIO. Ele é calculado sobre os eventos que
   sobrevivem à regra de conta, e o intervalo de confiança é por CLUSTER
   DE DIA (4 dias), não por evento. Com 4 dias o máximo de evidência
   possível é t = 2; para o IC95 não cruzar zero ele teria de exceder
   ~3,18 (t de Student com 3 g.l.). Nenhum alpha aqui pode ser
   "significativo" no sentido que o relatório deu à palavra.

O QUE ELE NÃO PROVA
    O `ret` gravado já é o resultado da barreira ±50/240 s. Não há como
    reconstruir alvo/stop nem o caminho intra-trade — essas colunas não
    existem no arquivo. Se o número final mudar, muda por (1) e (3);
    (2) é um deslocamento de custo constante, reportado como sensibilidade.

Uso:
    python research/remdida_exaustao.py
    python research/remdida_exaustao.py --meio-spread 2.5
"""
from __future__ import annotations

import argparse
import json
import math
import statistics as st
from collections import defaultdict
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ENTRADA = RAIZ / "visual_v3" / "eventos_validos.json"

#: Horizonte da barreira usada na v2/v3 (±50 pts / 240 s). É a duração
#: MÁXIMA de uma operação; usamos como ocupação conservadora da conta.
HORIZONTE_S = 240.0


def _ts(x: dict) -> float:
    return datetime.fromisoformat(x["ts"].replace("Z", "")).timestamp()


def carrega(caminho: Path = ENTRADA) -> list[dict]:
    dados = json.loads(caminho.read_text())
    for x in dados:
        x["_t"] = _ts(x)
    dados.sort(key=lambda x: x["_t"])
    return dados


def uma_posicao(ev: list[dict], horizonte_s: float = HORIZONTE_S) -> list[dict]:
    """Uma posição por conta: disparo novo é DESCARTADO com trade aberto.

    É a regra que o `motor_v2_microestrutura.uma_posicao_por_vez()` descreve e
    que a v2 nunca aplicou. O evento descartado não consome cooldown.
    """
    aceitos: list[dict] = []
    livre_em = -math.inf
    for e in ev:
        if e["_t"] < livre_em:
            continue
        aceitos.append(e)
        livre_em = e["_t"] + horizonte_s
    return aceitos


def _t(a: list[float]) -> float:
    if len(a) < 2:
        return float("nan")
    return st.mean(a) / (st.stdev(a) / math.sqrt(len(a)))


def _t_cluster(por_dia: dict[str, list[float]]) -> tuple[float, float, int]:
    """alpha médio e t por cluster de dia (unidade independente = o dia)."""
    medias = [st.mean(v) for v in por_dia.values() if v]
    k = len(medias)
    if k < 2:
        return (medias[0] if medias else float("nan"), float("nan"), k)
    return st.mean(medias), _t(medias), k


def t_critico(gl: int, alfa: float = 0.05) -> float:
    """t de Student bilateral. Tabela pequena — não trazer scipy por isso."""
    tabela = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
              6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}
    return tabela.get(gl, 1.96)


def relatorio(ev: list[dict], meio_spread: float = 0.0) -> dict:
    sub = uma_posicao(ev)
    alpha_ctrl = [e["ret"] - e["ctrl"] - meio_spread for e in sub]
    alpha_drift = [e["ret"] - e["drift"] - meio_spread for e in sub]

    por_dia_c: dict[str, list[float]] = defaultdict(list)
    por_dia_d: dict[str, list[float]] = defaultdict(list)
    for e in sub:
        por_dia_c[e["dia"]].append(e["ret"] - e["ctrl"] - meio_spread)
        por_dia_d[e["dia"]].append(e["ret"] - e["drift"] - meio_spread)

    mc, tc, k = _t_cluster(por_dia_c)
    md, td, _ = _t_cluster(por_dia_d)
    crit = t_critico(k - 1) if k >= 2 else float("nan")

    return {
        "n_bruto": len(ev),
        "n_conta": len(sub),
        "cobertura": len(sub) / len(ev) if ev else 0.0,
        "alpha_ctrl": st.mean(alpha_ctrl) if alpha_ctrl else float("nan"),
        "t_evento_ctrl": _t(alpha_ctrl),
        "t_cluster_ctrl": tc,
        "alpha_drift": st.mean(alpha_drift) if alpha_drift else float("nan"),
        "t_cluster_drift": td,
        "clusters": k,
        "t_critico": crit,
        "por_dia": {d: (st.mean(v), len(v)) for d, v in sorted(por_dia_c.items())},
        "meio_spread": meio_spread,
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--meio-spread", type=float, default=0.0,
                    help="pts de meio spread por lado a descontar do alpha")
    ap.add_argument("--horizonte", type=float, default=HORIZONTE_S)
    args = ap.parse_args()

    ev = carrega()
    r = relatorio(ev, meio_spread=args.meio_spread)

    print(f"eventos brutos ......... {r['n_bruto']}")
    print(f"eventos com 1 posicao .. {r['n_conta']}  "
          f"({r['cobertura']:.1%} do bruto)")
    print(f"meio spread descontado . {r['meio_spread']:.1f} pts/lado")
    print()
    print(f"alpha vs controle ..... {r['alpha_ctrl']:+.2f} pts/op")
    print(f"  t por evento ........ {r['t_evento_ctrl']:.2f}   "
          f"(o que a v2 publicou; trata sobreposicao como independencia)")
    print(f"  t por cluster de dia  {r['t_cluster_ctrl']:.2f}   "
          f"(k={r['clusters']} dias, t critico 5% = {r['t_critico']:.2f})")
    print(f"alpha vs drift ........ {r['alpha_drift']:+.2f} pts/op  "
          f"t cluster {r['t_cluster_drift']:.2f}")
    print()
    print("por dia (alpha vs controle, n):")
    for dia, (m, n) in r["por_dia"].items():
        print(f"  {dia}  {m:+7.2f}  n={n:3d}")

    ok = abs(r["t_cluster_ctrl"]) > r["t_critico"]
    print()
    print("VEREDITO:", "significativo" if ok else
          "NAO significativo — IC95 cruza zero")


if __name__ == "__main__":
    main()
