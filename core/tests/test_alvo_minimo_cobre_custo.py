"""O alvo tem de pagar o custo — senão a operação "ganha" e perde.

DEFEITO MEDIDO (09/12/2026, auditoria de QA)
    `alvo` vem do percentil 60 das pernadas (`ALVO_PCT`), sem piso. Em dia de
    pernada curta o alvo pode cair abaixo do custo:

        alvo 5,0 pts · custo passivo 5,06  →  fecha em −0,1

    A operação ATINGE o alvo e ainda perde dinheiro. Nada impedia.

A CORREÇÃO
    `piso = CUSTO_SEM_SPREAD + MARGEM_ALVO_PTS` (5,06 + 5,0 = 10,06).
    Usa `CUSTO_SEM_SPREAD` (não `CUSTO`): a entrada já cruza o spread
    porque é preenchida no ask/bid — o que falta superar é só a taxa.

POR QUE ESTE TESTE CHAMA A SESSÃO DE VERDADE
    A primeira versão espelhava a regra numa função local e checava o texto
    do arquivo-fonte. Ela passava com o piso removido — testava a cópia, não
    o código. Aqui a `SessaoA9` é instanciada, alimentada com pernadas e o
    `alvo` é lido do objeto real.

NOTAS DE FIXTURE (custaram 4 iterações, ficam registradas)
    - `SessaoA9()` nasce com `ativo=False`; sem `s.ativo = True` nada é
      calculado.
    - `empurra()` alimenta o acumulador incremental mas NÃO recalcula; quem
      calcula é `_recalcula()`, chamado de `passo()`.
    - `FILTRO_ZIG = 50`: amplitude abaixo disso não vira pernada.
"""
from __future__ import annotations

import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.parametros import (  # noqa: E402
    CUSTO_SEM_SPREAD,
    FILTRO_ZIG,
    MARGEM_ALVO_PTS,
)

PISO = CUSTO_SEM_SPREAD + MARGEM_ALVO_PTS


def _sessao(amplitudes: tuple[float, float], ciclos: int = 200) -> SessaoA9:
    """Sessão alimentada com alternância entre dois preços.

    A amplitude é a distância entre eles. Precisa ficar ACIMA de
    `FILTRO_ZIG` (50) para contar como pernada.
    """
    s = SessaoA9()
    s.ativo = True
    ts = 1_765_300_000.0
    for _ in range(ciclos):
        for preco in amplitudes:
            s.empurra(preco, ts)
            ts += 0.5
    s._recalcula()
    return s


def test_pct_bruto_pode_ficar_abaixo_do_custo() -> None:
    """PROVA QUE O DEFEITO É POSSÍVEL: o percentil cru não tem piso.

    Com `FILTRO_ZIG = 50` o alvo natural hoje é ~55, bem acima do custo —
    então o defeito está LATENTE, não ativo. Ele vira ativo se alguém baixar
    o filtro ou mexer no `ALVO_PCT`, e é isso que o piso impede.

    Este teste mede a fonte do valor: `a9.pct` de pernadas pequenas.
    """
    from winbookcore.dominio import a9

    pernadas_curtas = [2.0, 3.0, 4.0, 5.0, 6.0]
    cru = a9.pct(pernadas_curtas, 60)
    assert cru is not None and cru < CUSTO_SEM_SPREAD, (
        "o percentil cru deveria cair abaixo do custo neste cenário")


def test_alvo_da_sessao_nunca_fica_abaixo_do_custo() -> None:
    """O invariante, medido no objeto real: alvo >= custo + margem.

    Sem o piso em `sessao.py`, `self.alvo` desce até o percentil cru e a
    operação fecha negativa atingindo o alvo.
    """
    curta = 167_500.0 + FILTRO_ZIG + 5.0
    s = _sessao((167_500.0, curta))
    assert s.alvo is not None, "a sessão não calculou alvo: fixture inválida"
    assert s.alvo >= CUSTO_SEM_SPREAD, (
        f"alvo {s.alvo} < custo {CUSTO_SEM_SPREAD}: atinge o alvo e perde")
    assert s.alvo >= PISO - 1e-9, f"alvo {s.alvo} abaixo do piso {PISO}"


def test_liquido_no_alvo_e_positivo() -> None:
    """Aritmética de dinheiro: no alvo calculado, o resultado é > 0."""
    curta = 167_500.0 + FILTRO_ZIG + 5.0
    s = _sessao((167_500.0, curta))
    assert s.alvo is not None
    liquido = s.alvo - CUSTO_SEM_SPREAD
    assert liquido > 0, f"atingir o alvo rende {liquido:.2f} pts"


def test_piso_nao_encolhe_alvo_largo() -> None:
    """Pernadas grandes produzem alvo grande; o piso não pode cortá-lo."""
    s = _sessao((167_500.0, 167_650.0))
    assert s.alvo is not None, "fixture inválida"
    assert s.alvo > PISO, f"alvo largo {s.alvo} foi cortado para o piso {PISO}"


def test_piso_age_quando_o_alvo_bruto_e_pequeno(monkeypatch) -> None:
    """MORDIDA: com filtro de zigzag baixo, o alvo bruto cai e o piso salva.

    `FILTRO_ZIG` é lido por `_recalcula` via módulo. Baixando para 2 pts, as
    pernadas ficam minúsculas, `pct(...,60)` desce abaixo do custo — e é o
    piso que impede a sessão de operar um alvo que não paga a taxa.

    SEM o piso em `sessao.py`, `s.alvo` seria ~4 e este teste falha.
    """
    import winbookcore.aplicacao.sessao as S

    monkeypatch.setattr(S, "FILTRO_ZIG", 2)
    s = SessaoA9()
    s.ativo = True
    ts = 1_765_300_000.0
    for _ in range(200):
        for preco in (167_500.0, 167_506.0):
            s.empurra(preco, ts)
            ts += 0.5
    # Reconstrói o incremental com o filtro novo (nasceu com o antigo).
    s._zig = S.ZigZagIncremental(2)
    for m in s.mids_dia:
        s._alimenta_incremental(m)
    s._recalcula()

    assert s.alvo is not None, "fixture inválida: sem alvo"
    assert s.alvo >= PISO - 1e-9, (
        f"alvo {s.alvo} abaixo do piso {PISO}: sem o piso, a sessão "
        f"operaria um alvo que não paga o custo")


def test_piso_preserva_none() -> None:
    """Sessão sem pernadas suficientes não inventa alvo."""
    s = SessaoA9()
    assert s.alvo is None
