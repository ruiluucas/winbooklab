"""Base de medicao do A9: o que vale, o que foi descartado e por que.

Este arquivo e a FONTE para qualquer teste novo. Antes de rodar uma ideia,
regerar esta base — ela depende dos dados no Postgres e da lista de buracos de
captura, que muda conforme o coletor grava mais dias.

REGRAS (decididas com o operador em 20/11/2026)
    1. Bloco continuo de captura >= 10 min entra; menor que isso e descartado.
    2. Trade tem que estar INTEIRO dentro de um bloco valido.
    3. Trade fora de 10:00-17:00 sai (after-market; o A9 foi medido no pregao).
    4. Gap de PRECO nao exclui nada — mercado que anda e dado real.
       O que exclui e AUSENCIA DE DADO (buraco de captura).

BASE ATUAL (medida 20/11/2026, 4 dias)
    51 trades validos de 72 · -521,3 pts · -10,22 pts/op
    14,1 h de captura util em 4 dias parciais

POR QUE ISSO E POUCO
    Checkpoint de H1 do operador e a janela 10:00-11:00. Com 51 trades em 4
    dias o t-stat nao fecha e o portao reprova por amostra, nao por resultado.
    O gargalo aqui nao e estrategia: e rodar o coletor em pregao completo.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

BASE = Path("/home/rui/Projetos/winbooklab/research/base")


def main():
    BLOCOS = sys.argv[1] if len(sys.argv) > 1 else "/tmp/blocos_10.json"
    d = json.loads(Path(BLOCOS).read_text())
    v = d["validos"]

    BASE.mkdir(parents=True, exist_ok=True)
    destino = BASE / "a9_validos.json"
    destino.write_text(json.dumps({
        "fonte": "blocos_captura.py (min 10 min, pregao 10-17h)",
        "n": len(v),
        "pts": round(d["total_valido"], 2),
        "pts_op": round(d["total_valido"] / max(1, len(v)), 2),
        "trades": v,
        "blocos": d["blocos"],
    }, indent=1))

    print(f"base salva em {destino}")
    print(f"  {len(v)} trades · {d['total_valido']:+.1f} pts · "
          f"{d['total_valido']/max(1,len(v)):+.2f} pts/op")

    por_dia = {}
    for t in v:
        por_dia.setdefault(t["sessao_id"], []).append(t["pontos_liquidos"])
    print("\npor sessão:")
    for dia, p in sorted(por_dia.items()):
        print(f"  {dia}: {len(p):2d} trades · {sum(p):+7.1f} pts · {sum(p)/len(p):+7.2f}/op")


if __name__ == "__main__":
    main()
