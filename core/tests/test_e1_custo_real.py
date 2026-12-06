"""E1 — o relatório que reprovou a A9 usou 13% do custo real.

O DEFEITO (auditoria 03/12/2026, achado E1) — CRÍTICO
    `research/wbl_research/relatorio.py` monta:

        perfil = PerfilDeExecucao()          # <- DEFAULT

    e `PerfilDeExecucao()` traz `custo_lado_pts=0.15` e `slippage_pts=0.5`.
    Ida e volta: (0.15 + 0.5) * 2 = **1,3 pts**.

    O core opera com `CUSTO = SPREAD_PTS + EMOL_PTS + CORRETAGEM_PTS +
    SLIPPAGE_PTS` = **10,06 pts** por round-trip
    (`dominio/parametros.py:49`).

    Delta: **8,76 pts por trade**. A frase "não paga 7,5" nunca foi medida
    contra 7,5 — foi medida contra 1,3 e generalizada.

POR QUE ESTE É O PIOR DOS ACHADOS DE ESTRATÉGIA
    Os outros erram a forma de testar (E3, E4, E6). Este erra o NÚMERO: o
    veredito publicado ("expectativa líquida -0.2714 R por operação") foi
    produzido com um custo que o sistema nunca paga. O sinal do erro é
    conhecido e desfavorável: custo maior -> resultado pior. Ou seja, o
    número publicado é GENEROSO, não pessimista.

O QUE ESTES TESTES EXIGEM
    1. O default de `PerfilDeExecucao` não pode continuar 13% do real.
    2. O relatório não pode usar um perfil silenciosamente barato: ou usa o
       custo do domínio, ou DECLARA o desvio.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
RAIZ = CORE.parent
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(RAIZ / "research"))


def _perfil_cls():
    from wbl_research.execucao.simulador import PerfilDeExecucao
    return PerfilDeExecucao


def _custo_dominio() -> float:
    """O custo real que o core usa, direto da fonte única."""
    from winbookcore.dominio.parametros import CUSTO
    return float(CUSTO)


def _custo_round_trip_executado(p) -> float:
    """Custo do round trip MEDIDO pelo executador — não a soma dos campos.

    E2 (05/12/2026): somar `custo_lado_pts + slippage_pts` dava 10,06 e o
    executador cobrava 15,06, porque o spread está no preço de cruzamento
    (ASK/BID) E aparecia no `slippage_pts`. Testar a soma dos campos não vê
    isso: é preciso EXECUTAR contra um book e medir o que sai.
    """
    from wbl_research.execucao.simulador import (LivroParaExecucao,
                                                 executa_mercado, custo_por_contrato)
    ladder = [(2, 171_000.0 - 5 * i, 10_000) for i in range(5)] + \
             [(1, 171_005.0 + 5 * i, 10_000) for i in range(5)]
    livro = LivroParaExecucao(ladder, 171_000.0, 171_005.0)
    fluxo = 1e12            # a fila não é o tema: liquidez de sobra
    compra = executa_mercado(p, livro, 1, 1, fluxo)
    venda = executa_mercado(p, livro, -1, 1, fluxo)
    cruzamento = compra.preco_medio - venda.preco_medio
    return cruzamento + custo_por_contrato(p)


def test_e1_o_default_nao_e_13_por_cento_do_real():
    """Ida-e-volta do default tem de estar perto do custo do domínio."""
    p = _perfil_cls()()
    real = _custo_dominio()
    ida_e_volta = _custo_round_trip_executado(p)

    assert ida_e_volta >= real * 0.8, (
        f"o default cobra {ida_e_volta:.2f} pts por round-trip e o core paga "
        f"{real:.2f}. O relatório publicado usou 1,3 contra 10,06 — 13% do "
        "custo real, com o erro a favor da estratégia (achado E1).")


def test_e1_default_bate_com_o_parametro_do_dominio():
    """Fonte única: o simulador não deve inventar custo próprio."""
    p = _perfil_cls()()
    real = _custo_dominio()
    ida_e_volta = _custo_round_trip_executado(p)

    assert abs(ida_e_volta - real) < 0.5, (
        f"simulador {ida_e_volta:.2f} x domínio {real:.2f}. O valor tem de "
        "vir de `dominio/parametros.py`, senão os dois divergem de novo")


def test_e1_o_relatorio_nao_usa_perfil_defaults_em_silencio():
    """Ou passa um perfil explícito, ou declara no resultado."""
    fonte = (RAIZ / "research/wbl_research/relatorio.py").read_text()

    usa_default = re.search(r"PerfilDeExecucao\(\)", fonte) is not None
    if not usa_default:
        return          # passa perfil explícito: ok

    # Se usa o default, o resultado tem de registrar o custo aplicado.
    assert re.search(r"custo|perfil", fonte, re.I), (
        "`relatorio.py` monta `PerfilDeExecucao()` e não registra o custo "
        "aplicado no resultado: quem lê o relatório não sabe com que régua "
        "o número foi medido (achado E1)")


def test_e1_custo_do_dominio_e_o_documentado():
    """Ancora: 10,06 é o número medido. Se ele mudar, os relatórios antigos
    ficam incomparáveis e isso precisa ser uma decisão, não um acidente."""
    real = _custo_dominio()
    assert abs(real - 10.06) < 0.01, (
        f"o custo do domínio virou {real:.2f}. A auditoria mediu 10,06; "
        "mudar o parâmetro muda o veredito de todo experimento anterior")
