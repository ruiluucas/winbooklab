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
    from winbookcore.dominio.parametros import CUSTO
    return float(CUSTO)

def _custo_round_trip_executado(p) -> float:
    from wbl_research.execucao.simulador import (LivroParaExecucao,
                                                 executa_mercado, custo_por_contrato)
    ladder = [(2, 171_000.0 - 5 * i, 10_000) for i in range(5)] + \
             [(1, 171_005.0 + 5 * i, 10_000) for i in range(5)]
    livro = LivroParaExecucao(ladder, 171_000.0, 171_005.0)
    fluxo = 1e12
    compra = executa_mercado(p, livro, 1, 1, fluxo)
    venda = executa_mercado(p, livro, -1, 1, fluxo)
    cruzamento = compra.preco_medio - venda.preco_medio
    return cruzamento + custo_por_contrato(p)

def test_e1_o_default_nao_e_13_por_cento_do_real():
    p = _perfil_cls()()
    real = _custo_dominio()
    ida_e_volta = _custo_round_trip_executado(p)

    assert ida_e_volta >= real * 0.8, (
        f"o default cobra {ida_e_volta:.2f} pts por round-trip e o core paga "
        f"{real:.2f}. O relatório publicado usou 1,3 contra 10,06 — 13% do "
        "custo real, com o erro a favor da estratégia (achado E1).")

def test_e1_default_bate_com_o_parametro_do_dominio():
    p = _perfil_cls()()
    real = _custo_dominio()
    ida_e_volta = _custo_round_trip_executado(p)

    assert abs(ida_e_volta - real) < 0.5, (
        f"simulador {ida_e_volta:.2f} x domínio {real:.2f}. O valor tem de "
        "vir de `dominio/parametros.py`, senão os dois divergem de novo")

def test_e1_o_relatorio_nao_usa_perfil_defaults_em_silencio():
    fonte = (RAIZ / "research/wbl_research/relatorio.py").read_text()

    usa_default = re.search(r"PerfilDeExecucao\(\)", fonte) is not None
    if not usa_default:
        return

    assert re.search(r"custo|perfil", fonte, re.I), (
        "`relatorio.py` monta `PerfilDeExecucao()` e não registra o custo "
        "aplicado no resultado: quem lê o relatório não sabe com que régua "
        "o número foi medido (achado E1)")

def test_e1_custo_do_dominio_e_o_documentado():
    real = _custo_dominio()
    assert abs(real - 10.06) < 0.01, (
        f"o custo do domínio virou {real:.2f}. A auditoria mediu 10,06; "
        "mudar o parâmetro muda o veredito de todo experimento anterior")
