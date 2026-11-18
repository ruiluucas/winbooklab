"""Relatório de uma hipótese: evidência -> Monte Carlo -> portão.

Este é o CLI que fecha o circuito. Ele NÃO otimiza e NÃO procura parâmetros:
mede UMA hipótese e emite veredito — inclusive (e principalmente) quando o
veredito é reprovar.

    cd research
    WBL_RESEARCH_DSN=postgresql://... python -m wbl_research.relatorio

Saída: relatório em texto na tela e um JSON em `experimentos/` com hash da
execução (reprodutibilidade, princípio 8).
"""
from __future__ import annotations

import json
import os
import random
import statistics
import sys
from datetime import datetime, timezone

from .avaliacao import montecarlo, portao
from .dominio_compat import _raiz_do_repo
from .execucao.simulador import PerfilDeExecucao
from .experimento import PlanoDeExperimento, EspacoDeBusca, Parametro, Journal, impressao_do_ambiente
from .runner import RunnerDeExecucao


def monta_plano(sessoes: list[str], hashes: dict) -> PlanoDeExperimento:
    """O plano da baseline — pré-registrado, hash incluído no relatório."""
    # A baseline NÃO varre parâmetros: é o A9 literal (p60/p30). Um
    # `Parametro` com min == max seria um range degenerado — e o harness
    # recusa isso de propósito. O espaço de busca fica vazio de variação e o
    # plano declara que uma única combinação será avaliada.
    espaco = EspacoDeBusca(parametros=(
        Parametro(nome="alvo_pct", minimo=60, maximo=61, unidade="percentil",
                  justificativa="A9 medido usa p60; baseline é o A9 literal",
                  discreto=True),
        Parametro(nome="stop_pct", minimo=30, maximo=31, unidade="percentil",
                  justificativa="A9 medido usa p30; baseline é o A9 literal",
                  discreto=True),
    ), max_combinacoes=1)
    return PlanoDeExperimento(
        nome="a9-baseline",
        hipotese=("O A9, executado com latência e fila realistas sobre o livro "
                  "do MT5, tem expectativa líquida positiva em R por operação."),
        espaco=espaco,
        criterios={"ruina_max": 0.01, "drawdown_max": 0.20,
                   "folga_margem_min": 2.0},
        dados={"sessoes": sessoes, "hashes": hashes,
               "fonte": "wbl-db (book + tick)"},
        semente=42,
        baseline=None,
        autor="harness",
    )


def relatorio(n_simulacoes: int = 2_000, semente: int = 42) -> dict:
    from .mercado.banco import carrega_todas
    from .estrategias.a9 import EstrategiaA9

    dados = carrega_todas()
    plano = monta_plano(sorted(dados), {k: v["sha"] for k, v in dados.items()})

    perfil = PerfilDeExecucao()
    resultado = RunnerDeExecucao(perfil).roda(EstrategiaA9(), dados)
    trades = resultado.trades

    em_r = [t.em_r for t in trades]
    expectancia = statistics.fmean(em_r) if em_r else 0.0
    desvio = statistics.stdev(em_r) if len(em_r) > 1 else 0.0

    limites = montecarlo.LimitesDeRisco(capital_inicial=100_000.0)
    mc = montecarlo.simula(trades, limites, random.Random(semente),
                           n_simulacoes=n_simulacoes, tamanho_bloco=5,
                           modo="operacao")

    journal = Journal(os.path.join(_raiz_do_repo(), "research", "experimentos",
                                   "journal.jsonl"))
    tentativas = max(1, journal.tentativas_declaradas())

    ev = portao.Evidencia(
        n_sessoes=len(dados), n_trades=len(trades),
        expectancia_r=expectancia, desvio_r=desvio,
        mc=mc, limites=limites,
        tentativas_declaradas=tentativas,
        resultado_vs_baseline=None,      # a baseline É a estratégia
        regime_estavel=None,
    )
    veredito = portao.avalia(ev, exigir_baseline=False)

    journal.registrar({"plano_hash": plano.hash(), "tentativa":
                       tentativas + 1,
                       "parametros": {"estrategia": "a9-literal"},
                       "metrica": expectancia, "aprovado": veredito.aprovado,
                       "motivos": [str(v) for v in veredito.vetos]})

    saida = {
        "quando": datetime.now(timezone.utc).isoformat(),
        "ambiente": impressao_do_ambiente(),
        "plano_hash": plano.hash(),
        "sessoes": sorted(dados),
        "hashes_dados": plano.dados["hashes"],
        "execucao": {
            "trades": len(trades),
            "ordens_enviadas": resultado.ordens_enviadas,
            "nao_executadas": resultado.ordens_nao_executadas,
            "parciais": resultado.ordens_parciais,
            "perfil": {"latencia_ms": perfil.latencia_ms,
                       "fracao_disponivel": perfil.fracao_disponivel,
                       "custo_lado_pts": perfil.custo_lado_pts,
                       "slippage_pts": perfil.slippage_pts},
        },
        "metricas": {
            "expectancia_r": expectancia,
            "desvio_r": desvio,
            "pontos_liquidos_total": sum(t.pontos_liquidos for t in trades),
            "por_sessao": {
                sid: [round(sum(t.pontos_liquidos for t in trades
                                if t.sessao_id == sid), 1),
                      sum(1 for t in trades if t.sessao_id == sid)]
                for sid in sorted(dados)},
        },
        "montecarlo": {
            "n_simulacoes": mc.n_simulacoes, "n_blocos": mc.n_blocos,
            "prob_ruina": mc.prob_ruina,
            "prob_chamada_margem": mc.prob_chamada_margem,
            "drawdown_max": mc.drawdown_max,
            "cvar_95_pts": mc.cvar_95_pts, "cvar_99_pts": mc.cvar_99_pts,
            "patrimonio_final_medio": mc.patrimonio_final_medio,
            "folga_margem_minima": mc.folga_margem_minima,
            "amostra_suficiente": mc.amostra_suficiente,
            "avisos": mc.avisos,
        },
        "veredito": {"aprovado": veredito.aprovado,
                     "motivos": [str(v) for v in veredito.vetos]},
    }

    destino = os.path.join(_raiz_do_repo(), "research", "experimentos",
                           f"a9-baseline-{datetime.now():%Y%m%d-%H%M%S}.json")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(saida, f, indent=2, ensure_ascii=False, default=str)
    saida["_arquivo"] = destino
    return saida


def imprime(s: dict) -> None:
    e, m, mc = s["execucao"], s["metricas"], s["montecarlo"]
    print("=" * 68)
    print(f"RELATÓRIO — {len(s['sessoes'])} sessões: {', '.join(s['sessoes'])}")
    print("=" * 68)
    print(f"plano (hash)      : {s['plano_hash'][:16]}")
    print(f"execução          : {e['trades']} trades | {e['ordens_enviadas']} "
          f"ordens | {e['nao_executadas']} não executadas | "
          f"{e['parciais']} parciais")
    print(f"premissas         : latência {e['perfil']['latencia_ms']} ms, "
          f"fila {e['perfil']['fracao_disponivel']:.0%}, "
          f"custo {e['perfil']['custo_lado_pts']} pts/lado, "
          f"slippage {e['perfil']['slippage_pts']} pts")
    print("-" * 68)
    print(f"expectativa       : {m['expectancia_r']:+.4f} R/operação "
          f"(desvio {m['desvio_r']:.3f})")
    print(f"pontos líquidos   : {m['pontos_liquidos_total']:+.1f}")
    for sid, (pts, n) in m["por_sessao"].items():
        print(f"  {sid}        : {pts:+8.1f} pts em {n} trades")
    print("-" * 68)
    print(f"monte carlo       : {mc['n_simulacoes']} sims, {mc['n_blocos']} blocos")
    print(f"  P(ruína)        : {mc['prob_ruina']:.3%}")
    print(f"  P(margem)       : {mc['prob_chamada_margem']:.3%}")
    print(f"  DD máximo       : {mc['drawdown_max']:.2%}")
    print(f"  CVaR 95 / 99    : {mc['cvar_95_pts']:.1f} / {mc['cvar_99_pts']:.1f} pts")
    print(f"  folga margem mín: {mc['folga_margem_minima']:.2f}x")
    print(f"  patrimônio médio: R$ {mc['patrimonio_final_medio']:,.2f}")
    if mc["avisos"]:
        for a in mc["avisos"]:
            print(f"  AVISO           : {a}")
    print("=" * 68)
    v = s["veredito"]
    if v["aprovado"]:
        print("VEREDITO: APROVADO")
    else:
        print("VEREDITO: REPROVADO")
        for motivo in v["motivos"]:
            print(f"  - {motivo}")
    print("=" * 68)
    print(f"relatório salvo em: {s['_arquivo']}")


if __name__ == "__main__":
    imprime(relatorio())
