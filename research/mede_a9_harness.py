"""Mede o A9 pelo HARNESS (latencia + custo) e guarda os trades para o grafico.

POR QUE NAO USAR `SessaoA9` DIRETO
    Medido nesta sessao: rodar a `SessaoA9` crua nos mesmos 3 dias devolve
    +902 pts / 41 trades; o baseline registrado diz -1081,7 pts / 59 trades.
    A diferenca nao e bug — e metodo. O harness aplica
      - latencia de livro (a ordem ve o livro do snapshot SEGUINTE, nao o que
        disparou o sinal — `latencia_ms=50`);
      - custo por lado + slippage (`custo_lado_pts=0.15`, `slippage_pts=0.5`);
      - fracao disponivel no topo do livro (`fracao_disponivel=0.25`);
      - fechamento forcado no fim da sessao.
    O portao compara contra o baseline medido com este setup; comparar o numero
    cru com ele seria comparar coisas diferentes.

SAIDA
    JSON com os trades de cada sessao mais o resumo. `pontos_liquidos` ja vem
    com custo — o bruto e o liquido nao se misturam aqui.
"""
import json
import sys
from dataclasses import asdict

sys.path.insert(0, "/home/rui/Projetos/winbooklab/research")

from wbl_research.estrategias.a9 import EstrategiaA9
from wbl_research.mercado.banco import carrega_todas
from wbl_research.runner import PerfilDeExecucao, RunnerDeExecucao


def main() -> None:
    saida = sys.argv[1] if len(sys.argv) > 1 else "/tmp/a9_harness.json"

    sessoes = carrega_todas()
    print(f"sessoes: {sorted(sessoes)}", flush=True)

    perfil = PerfilDeExecucao()
    runner = RunnerDeExecucao(perfil, latencia_livro_idx=1, so_mid_distinto=True)
    res = runner.roda(EstrategiaA9(), sessoes)

    trades = [asdict(t) for t in res.trades]
    por_sessao = {}
    for t in trades:
        por_sessao.setdefault(t["sessao_id"], []).append(t["pontos_liquidos"])

    resumo = {}
    for sid, pnls in sorted(por_sessao.items()):
        resumo[sid] = {
            "n": len(pnls),
            "pts": round(sum(pnls), 1),
            "pts_op": round(sum(pnls) / len(pnls), 2),
        }

    total = sum(t["pontos_liquidos"] for t in trades)
    print(f"\ntrades: {len(trades)} | total {total:.1f} pts", flush=True)
    for sid, r in resumo.items():
        print(f"  {sid}: {r['n']:3d} trades | {r['pts']:8.1f} pts | {r['pts_op']:+.2f}/op", flush=True)

    json.dump(
        {"trades": trades, "resumo": resumo, "total_pts": round(total, 1)},
        open(saida, "w"),
    )
    print(f"\nescrito {saida}", flush=True)


if __name__ == "__main__":
    main()
