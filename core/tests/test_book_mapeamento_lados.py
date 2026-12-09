"""O book chega com BID e ASK, e o ASK está onde o datum diz (08/12/2026).

O DEFEITO QUE ESTE TESTE TRAVA

    `carrega_book` filtrava o book com o mapeamento do coletor ANTIGO:

        lado = 2 (BID) e nivel between 0 and 4
        lado = 1 (ASK) e nivel between 5 and 9

    O coletor de hoje grava **10 níveis por lado**, com o ASK em **10..19**.
    Medido no banco de 08/12:

        lado=2  níveis 0..9    2.314.440 linhas
        lado=1  níveis 10..19  2.314.440 linhas
        o filtro antigo pegava  1.157.220 -> metade do BID e ZERO ASK

    E `pivot_book` subtraía 5 do ASK (`10 - 5 = 5`), o que jogava todo nível
    fora de `n <= 2`. Resultado: `pivot_book` devolvia 0 linhas, o sensor
    virava vazio e o **gatilho da Exaustão nunca avaliava nada**.

    A falha parecia "estratégia sem sinal". Era o book chegando pela metade —
    o tipo de defeito que só aparece quando se audita o DADO, não a estratégia.

POR QUE TESTAR O CÓDIGO E NÃO O BANCO

    O banco tem um dia só (08/12); um teste que dependa dele quebra quando os
    dados rotacionarem. Aqui se trava o MAPEAMENTO: que o ASK é 10..19 e que
    10 é o primeiro nível, não 5. Se o coletor mudar de novo, este teste
    falha e obriga a atualizar os dois lados juntos.
"""
from __future__ import annotations

import pathlib
import re
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

from winbookcore.dominio.lado import LADO_ASK, LADO_BID  # noqa: E402

MOTOR = RAIZ / "research" / "motor_v2_microestrutura.py"


def _fonte() -> str:
    return MOTOR.read_text(encoding="utf-8")


def test_os_lados_sao_bid_2_e_ask_1():
    """A convenção vem do MT5, não deste projeto — travar em âncora."""
    assert LADO_BID == 2
    assert LADO_ASK == 1


def test_carrega_book_pede_o_ask_em_10_a_19():
    """O filtro SQL tem de casar com o que o COLETOR grava hoje."""
    src = _fonte()
    assert "lado = 1 and nivel between 10 and 19" in src, (
        "`carrega_book` não pede o ASK em 10..19. Com o mapeamento antigo "
        "(5..9) ele devolve ZERO linhas de ASK, `pivot_book` cai para 0 e o "
        "gatilho nunca avalia nada (medido em 08/12/2026).")
    assert "lado = 2 and nivel between 0 and 9" in src, (
        "o BID hoje tem 10 níveis (0..9); pedir 0..4 joga metade fora")


def test_o_filtro_antigo_nao_voltou():
    """`5 and 9` para o ASK é o formato morto — não pode reaparecer."""
    src = _fonte()
    assert "lado = 1 and nivel between 5 and 9" not in src, (
        "voltou o filtro do coletor antigo (ASK em 5..9). O coletor grava "
        "10..19; este filtro descarta todo o ASK.")


def test_pivot_book_normaliza_o_ask_a_partir_de_10():
    """O offset do ASK tem de ser 10, não 5."""
    src = _fonte()
    # a linha que normaliza o ladder
    achado = re.search(r'b\["n"\]\s*=\s*np\.where\([^)]*b\["nivel"\]\s*-\s*(\d+)',
                       src)
    assert achado, "não achei a normalização do ladder em `pivot_book`"
    offset = int(achado.group(1))
    assert offset == 10, (
        f"`pivot_book` subtrai {offset} do nível do ASK. Com 10..19 no banco e "
        f"offset {offset}, o topo normalizado vira {10 - offset} e todo nível "
        f"cai fora de `n <= 2` — o ASK some inteiro.")


def test_pivot_book_produz_bid0_e_ask0_de_um_book_real():
    """Teste de comportamento: com 10 níveis por lado, sobra topo dos dois."""
    import numpy as np
    import pandas as pd

    sys.path.insert(0, str(RAIZ / "research"))
    import motor_v2_microestrutura as M  # noqa: PLC0415

    ts = pd.Timestamp("2026-12-08 10:00:00", tz="America/Sao_Paulo")
    linhas = []
    for nivel in range(10):                      # BID 0..9
        linhas.append((ts, LADO_BID, nivel, 167_000.0 - 5 * nivel, 10.0))
    for nivel in range(10, 20):                  # ASK 10..19
        linhas.append((ts, LADO_ASK, nivel, 167_005.0 + 5 * (nivel - 10), 10.0))
    bk = pd.DataFrame(linhas, columns=["ts", "lado", "nivel", "preco", "volume"])

    pb = M.pivot_book(bk)
    assert len(pb) == 1, (
        "com 10 níveis por lado o pivot tem de sair com 1 linha; vier vazio "
        "significa que o ASK foi descartado no filtro de nível")
    linha = pb.iloc[0]
    assert linha["bid0"] == 167_000.0
    assert linha["ask0"] == 167_005.0
    assert linha["ask0"] > linha["bid0"], "spread tem de ser positivo"
    assert not np.isnan(linha["qbid0"]) and linha["qbid0"] > 0
