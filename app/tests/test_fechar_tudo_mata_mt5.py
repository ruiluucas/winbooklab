"""O "Fechar tudo" dá tempo de matar o MT5 (07/12/2026).

O SINTOMA (relatado pelo dono)
    "estou fechando o app, e o metatrader não fecha, precisando fechar na mão.
     quando abro o Win Book Lab de volta, ele abre na minha cara (mt5)"

    As duas queixas são UM bug só: o MT5 não morria ao fechar, continuava de
    pé, e reaparecia na abertura seguinte.

A CAUSA — NÃO era o `derrubar`
    `derrubar({tudo})` está correto: ordem `core -> andaime -> db -> ponte ->
    mt5`, e `matarWine()` roda `wineserver -k`. Medido, ele completa os 7
    passos em 6.002 ms.

    O app DESISTIA antes. O `before-quit` tinha um teto fixo de 4 s:

        docker compose stop core db   (container vivo) -> 15.456 ms
        PRAZO_LIMPEZA_MS                              ->  4.000 ms

    O `setTimeout` chamava `libera()` no meio do `compose stop`; o processo
    morria e `ponte`, `mt5` e `wine` nunca rodavam. O `wineserver`, vivo,
    religava o terminal a cada ~4 s — e ele aparecia "na cara" na abertura
    seguinte.

O CONSERTO
    Prazo proporcional ao pedido: 45 s com `tudo` (5× o medido, folga para
    máquina carregada), 4 s nos demais casos. O teto continua existindo —
    impedir o usuário de sair nunca é aceitável —, só que dimensionado.

ESTES TESTES
    São de TEXTO sobre `app/main.js`: o prazo tem que ser escolhido pelo modo.
    Executar o `before-quit` de verdade exigiria um Electron inteiro.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

MAIN = Path(__file__).resolve().parents[1] / "main.js"


@pytest.fixture(scope="module")
def texto() -> str:
    assert MAIN.exists(), f"main.js não encontrado em {MAIN}"
    return MAIN.read_text(encoding="utf-8")


def _prazo_limpeza(texto: str) -> str:
    m = re.search(r"const PRAZO_LIMPEZA_MS\s*=\s*([^;]+);", texto)
    assert m, "PRAZO_LIMPEZA_MS não encontrado em main.js"
    return m.group(1).strip()


def test_prazo_do_fechar_tudo_e_maior_que_o_compose_stop_medido(texto: str):
    """15.456 ms é o `compose stop` com container vivo. 4 s desistia no meio."""
    expr = _prazo_limpeza(texto)
    m = re.search(r"tudo'\s*\?\s*(\d+)\s*:\s*(\d+)", expr)
    assert m, (
        f"o prazo não distingue `tudo` do resto (achei: {expr!r}). Com um valor "
        f"fixo de 4 s, o `compose stop` (15.456 ms) é interrompido e o MT5 "
        f"nunca é morto")
    com_tudo, sem_tudo = int(m.group(1)), int(m.group(2))
    assert com_tudo >= 20_000, (
        f"prazo com `tudo` = {com_tudo} ms; o `compose stop` medido leva "
        f"15.456 ms e ainda faltam ponte, mt5 e wine")
    assert sem_tudo <= 5_000, (
        f"prazo sem `tudo` = {sem_tudo} ms; o caminho rápido não deve esperar "
        f"o preço do fechamento completo")


def test_matar_wine_nao_e_pulado_no_fechar_tudo(texto: str):
    """O passo que fecha o terminal não pode estar sob `!fecharApp` só.

    Achado escrevendo este teste: `matarWine()` vive em `lib/stack.js`, não em
    `main.js`. A primeira versão procurava no arquivo errado e falhava — e o
    erro era do TESTE, não do código.
    """
    codigo = (MAIN.parent / "lib" / "stack.js").read_text(encoding="utf-8")
    assert "await matarWine()" in codigo, (
        "`matarWine()` não é chamado — sem ele o wineserver relança o terminal")

    # A condição que o guarda não pode ser só `!fecharApp`: com `tudo`,
    # `fecharApp` é falso e a expressão passa, mas o inverso (alguém pôr
    # `tudo` sob `!fecharApp` por engano) mataria o MT5 errado. O que importa
    # é que `tudo` NÃO desligue o passo.
    m = re.search(r"if \(([^)]*fecharApp[^)]*)\)\s*\{[^}]*matarWine", codigo, re.S)
    if m:
        cond = m.group(1)
        assert "tudo" not in cond or "!tudo" not in cond, (
            f"o guarda de `matarWine` ({cond!r}) pode desligá-lo em `tudo`")


def test_wineserver_k_continua_sendo_o_mecanismo(texto: str):
    """Matar o PID do terminal não basta: o wineserver relança a cada ~4 s."""
    stack = MAIN.parent / "lib" / "stack.js"
    codigo = stack.read_text(encoding="utf-8")
    assert "'wineserver', '-k'" in codigo or "wineserver -k" in codigo, (
        "o `wineserver -k` sumiu de stack.js — sem ele o terminal volta")
