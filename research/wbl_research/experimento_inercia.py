"""H-2026-11-19 — filtro de inércia (MM curta) e saída por inércia no A9.

MEDE, NÃO ESCOLHE
    Para cada combinação (janela, limiar, sair_por_inércia) roda o A9 embrulhado
    sobre as MESMAS sessões, com o MESMO perfil de execução, e reporta:
    trades, pontos líquidos, R/operação, acertos, vetos e saídas por inércia.
    O baseline é o A9 literal na mesma sessão — a diferença permitida é só a
    hipótese.

    Não há "melhor parâmetro" no relatório sem o portão: a tabela mostra o
    bruto, e o veredito só sai com amostra suficiente (`portao.avalia`).
    Varredura sobre 1 sessão = brinquedo, e o relatório diz isso.

DUAS FONTES, DE PROPÓSITO (pedido do dono em 19/11)
    --fonte pesquisa : `wbl-db` (book + tick de 16 a 18/11)
    --fonte hoje     : banco da captura de 19/11 (book_seg + tick)
    --fonte ambas    : as duas juntas, marcando a sessão de cada trade.

USO
    WBL_RESEARCH_DSN=postgresql://postgres:...@127.0.0.1:5435/mercado \
      ../.venv/bin/python -m wbl_research.experimento_inercia --fonte ambas
"""
from __future__ import annotations

import argparse
import itertools
import json
import os
import statistics
import sys
from dataclasses import asdict
from datetime import datetime

from .execucao.simulador import PerfilDeExecucao
from .runner import RunnerDeExecucao
from .estrategias.a9 import EstrategiaA9
from .estrategias.a9_inercia import EstrategiaA9Inercia

# Varredura: janelas em snapshots (~100 ms) -> 10 s, 30 s, 60 s
JANELAS = (20, 50, 100)
LIMIARES = (0.0, 0.25, 0.5, 1.0)      # pts por snapshot
SAIR = (False, True)


def _carrega(fonte: str) -> dict:
    from .mercado.banco import carrega_sessao, listar_sessoes, _dsn

    if fonte in ("pesquisa", "ambas"):
        dsn = os.getenv("WBL_RESEARCH_DSN") or os.getenv("DATABASE_URL")
        # `--so-dia` restringe a varredura a UMA sessão (hoje). Rodar a
        # varredura inteira em cima de sessões misturadas esconde de onde vem
        # o ganho (e o teste de hoje, sozinho, não mede 3 dias).
        alvo = os.getenv("WBL_RESEARCH_SO_DIA")
        ids = [alvo] if alvo else listar_sessoes(dsn)
        dados = {sid: carrega_sessao(sid, dsn) for sid in ids}
    else:
        dados = {}
    if fonte in ("hoje", "ambas"):
        # O banco da captura usa o MESMO schema do core (book + tick), então
        # o carregador de sessões serve: só muda o DSN.
        dsn_hoje = os.getenv("WBL_RESEARCH_DSN_HOJE")
        if not dsn_hoje:
            raise SystemExit("--fonte hoje exige WBL_RESEARCH_DSN_HOJE")
        alvo = os.getenv("WBL_RESEARCH_SO_DIA")
        ids = [alvo] if alvo else listar_sessoes(dsn_hoje)
        for sid in ids:
            dados[f"hoje-{sid}"] = carrega_sessao(sid, dsn_hoje)
    if not dados:
        raise SystemExit("nenhuma sessão carregada")
    return dados


def _roda(estrategia, dados, perfil):
    r = RunnerDeExecucao(perfil).roda(estrategia, dados)
    t = r.trades
    pts = sum(x.pontos_liquidos for x in t)
    em_r = [x.em_r for x in t]
    return {
        "trades": len(t),
        "pts": round(pts, 1),
        "expectancia_r": round(statistics.fmean(em_r), 4) if em_r else 0.0,
        "acertos": sum(1 for x in t if x.pontos_liquidos > 0),
        "por_sessao": {sid: [round(p, 1), n] for sid, p, n in _por_sessao(t)},
        "vetos": getattr(estrategia, "vetos", 0),
        "saidas_inercia": getattr(estrategia, "saidas_por_inercia", 0),
        "nao_executadas": r.ordens_nao_executadas,
        "detalhe": [{"sessao": x.sessao_id, "dir": x.direcao,
                     "entrada": x.entrada, "saida": x.saida,
                     "liq": round(x.pontos_liquidos, 1),
                     "motivo": x.motivo, "r": round(x.em_r, 2)}
                    for x in t],
    }


def _por_sessao(trades):
    ids = sorted({x.sessao_id for x in trades})
    for sid in ids:
        g = [x for x in trades if x.sessao_id == sid]
        yield sid, sum(x.pontos_liquidos for x in g), len(g)


def roda_varredura(dados: dict, perfil: PerfilDeExecucao) -> dict:
    base = _roda(EstrategiaA9(), dados, perfil)
    linhas = []
    for janela, limiar, sair in itertools.product(JANELAS, LIMIARES, SAIR):
        est = EstrategiaA9Inercia(janela=janela, limiar_pts_snap=limiar,
                                  sair_por_inercia=sair)
        r = _roda(est, dados, perfil)
        r.update({"janela": janela, "limiar": limiar, "sair": sair,
                  "delta_pts": round(r["pts"] - base["pts"], 1),
                  "delta_r": round(r["expectancia_r"] - base["expectancia_r"], 4)})
        linhas.append(r)
    return {"baseline": base, "linhas": linhas,
            "sessoes": sorted(dados),
            "perfil": asdict(perfil)}


def imprime(s: dict) -> None:
    b = s["baseline"]
    print("=" * 96)
    print(f"A9 + INÉRCIA — sessões: {', '.join(s['sessoes'])}")
    print(f"perfil: latência {s['perfil']['latencia_ms']} ms · "
          f"custo {s['perfil']['custo_lado_pts']} pts/lado · "
          f"slippage {s['perfil']['slippage_pts']} pts")
    print("=" * 96)
    print(f"{'BASELINE A9 literal':30s} trades {b['trades']:3d}  "
          f"pts {b['pts']:+8.1f}  R/op {b['expectancia_r']:+.4f}  acertos {b['acertos']}")
    print(f"{'':30s} por sessão: {b['por_sessao']}")
    for x in b["detalhe"]:
        print(f"{'':30s}  {x['sessao']} {'compra' if x['dir'] > 0 else 'venda':>6} "
              f"{x['entrada']:9.1f} -> {x['saida']:9.1f}  {x['liq']:+7.1f}  {x['motivo']}")
    print("-" * 96)
    print(f"{'jan':>4} {'limiar':>6} {'sai':>4} | {'trades':>6} {'pts':>9} "
          f"{'R/op':>8} {'acertos':>7} {'vetos':>6} {'saídas':>6} | {'Δ pts':>8} {'Δ R':>8}")
    ordenadas = sorted(s["linhas"], key=lambda x: x["pts"], reverse=True)
    for r in ordenadas:
        print(f"{r['janela']:4d} {r['limiar']:6.2f} {str(r['sair']):>4} | "
              f"{r['trades']:6d} {r['pts']:9.1f} {r['expectancia_r']:8.4f} "
              f"{r['acertos']:7d} {r['vetos']:6d} {r['saidas_inercia']:6d} | "
              f"{r['delta_pts']:+8.1f} {r['delta_r']:+8.4f}")
    print("=" * 96)
    melhor = ordenadas[0]
    print(f"melhor bruto: janela={melhor['janela']} limiar={melhor['limiar']} "
          f"sair={melhor['sair']} -> {melhor['pts']:+.1f} pts "
          f"(baseline {b['pts']:+.1f}, Δ {melhor['delta_pts']:+.1f})")
    n_sess = len(s["sessoes"])
    if n_sess < 5:
        print(f"\nATENÇÃO: {n_sess} sessão(ões). O portão exige 20 — este número "
              "é bruto e NÃO aprova nada (docs/RESEARCH.md).")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fonte", choices=("pesquisa", "hoje", "ambas"),
                    default="ambas")
    ap.add_argument("--json", default=None)
    a = ap.parse_args(argv)
    dados = _carrega(a.fonte)
    s = roda_varredura(dados, PerfilDeExecucao())
    imprime(s)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({"quando": datetime.now().isoformat(), **s}, f,
                      indent=2, ensure_ascii=False)
        print(f"\njson: {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
