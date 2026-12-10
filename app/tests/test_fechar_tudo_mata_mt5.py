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
    codigo = (MAIN.parent / "lib" / "stack.js").read_text(encoding="utf-8")
    assert "await matarWine()" in codigo, (
        "`matarWine()` não é chamado — sem ele o wineserver relança o terminal")

    m = re.search(r"if \(([^)]*fecharApp[^)]*)\)\s*\{[^}]*matarWine", codigo, re.S)
    if m:
        cond = m.group(1)
        assert "tudo" not in cond or "!tudo" not in cond, (
            f"o guarda de `matarWine` ({cond!r}) pode desligá-lo em `tudo`")

def test_wineserver_k_continua_sendo_o_mecanismo(texto: str):
    stack = MAIN.parent / "lib" / "stack.js"
    codigo = stack.read_text(encoding="utf-8")
    assert "'wineserver', '-k'" in codigo or "wineserver -k" in codigo, (
        "o `wineserver -k` sumiu de stack.js — sem ele o terminal volta")
