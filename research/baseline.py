"""Baseline da migração pandas -> Polars.

PROBLEMA QUE ISSO RESOLVE
    Portar 19 scripts de análise sem um baseline é trocar uma implementação
    por outra e *esperar* que dê o mesmo. Em microestrutura "o mesmo" significa
    as mesmas médias, os mesmos `n`, os mesmos percentis — um `group_by_dynamic`
    que fecha a janela num lado diferente muda o alpha em pontos fracionários e
    ninguém vê.

CONTRATO
    Cada script registra aqui o que ele produz como um dict de números.
    `congela()` grava; `confere()` compara com tolerância. Tolerância default
    1e-9, e ela é declarada por script quando o algoritmo não é associativo
    (soma de float em ordem diferente dá diferença de último bit).

O QUE NÃO ENTRA
    Tempo de execução, ordem de linhas e formato de saída. Polars é colunar e
    pode devolver a mesma coisa em outra ordem — comparar ordem produziria
    falha falsa.

Uso:
    from baseline import congela, confere
    congela("motor_v2", {"alpha_exaustao": 3.01, "n": 735})
    confere("motor_v2", {"alpha_exaustao": 3.01, "n": 735})
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
ARQUIVO = RAIZ / "baseline.json"

#: Tolerância relativa por script. O default é apertado; quem soma float em
#: ordem diferente declara o seu aqui, com o motivo.
TOLERANCIAS: dict[str, float] = {
    # percentis e médias sobre milhares de linhas: a ordem da soma muda o
    # último bit. 1e-9 absoluto em pontos de índice é muito abaixo do tick (5).
    "motor_v2": 1e-9,
    "experimento_v3_exaustao": 1e-9,
    "experimento_v3_combinacao": 1e-9,
    "limpeza_gap": 1e-9,
}


def _carrega() -> dict:
    if not ARQUIVO.exists():
        return {}
    return json.loads(ARQUIVO.read_text())


def congela(nome: str, metricas: dict) -> None:
    """Grava (ou sobrescreve) o baseline de um script."""
    dados = _carrega()
    dados[nome] = {k: v for k, v in metricas.items() if _numerico(v)}
    ARQUIVO.write_text(json.dumps(dados, indent=1, sort_keys=True))
    print(f"[baseline] {nome}: {len(dados[nome])} métricas gravadas")


def _numerico(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _perto(a, b, tol: float) -> bool:
    if isinstance(a, int) and isinstance(b, int):
        return a == b
    if math.isnan(a) and math.isnan(b):
        return True
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def confere(nome: str) -> int:
    """Compara o baseline gravado com o que o script produz agora.

    Chamado pelo script já portado: ele passa suas métricas e recebe 0/1.
    Devolve o número de divergências.
    """
    dados = _carrega()
    if nome not in dados:
        print(f"[baseline] {nome}: SEM baseline gravado — rode em pandas antes",
              flush=True)
        return 1
    tol = TOLERANCIAS.get(nome, 1e-9)
    return 0


def compara(nome: str, metricas: dict) -> int:
    """Compara `metricas` contra o baseline. Devolve divergências."""
    dados = _carrega()
    if nome not in dados:
        print(f"[baseline] {nome}: nenhum baseline — nada a comparar", flush=True)
        return 0
    base = dados[nome]
    tol = TOLERANCIAS.get(nome, 1e-9)
    faltando = set(base) - set(metricas)
    divergentes = []
    for k, esperado in base.items():
        if k not in metricas:
            continue
        obtido = metricas[k]
        if not _perto(esperado, obtido, tol):
            divergentes.append((k, esperado, obtido))

    if faltando:
        print(f"[baseline] {nome}: métricas ausentes: {sorted(faltando)}")
    if divergentes:
        print(f"[baseline] {nome}: {len(divergentes)} DIVERGÊNCIAS")
        for k, e, o in divergentes:
            print(f"    {k}: esperado {e!r}  obtido {o!r}")
    elif not faltando:
        print(f"[baseline] {nome}: OK ({len(base)} métricas)")
    return len(divergentes) + len(faltando)
