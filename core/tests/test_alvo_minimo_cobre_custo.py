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
    from winbookcore.dominio import a9

    pernadas_curtas = [2.0, 3.0, 4.0, 5.0, 6.0]
    cru = a9.pct(pernadas_curtas, 60)
    assert cru is not None and cru < CUSTO_SEM_SPREAD, (
        "o percentil cru deveria cair abaixo do custo neste cenário")

def test_alvo_da_sessao_nunca_fica_abaixo_do_custo() -> None:
    curta = 167_500.0 + FILTRO_ZIG + 5.0
    s = _sessao((167_500.0, curta))
    assert s.alvo is not None, "a sessão não calculou alvo: fixture inválida"
    assert s.alvo >= CUSTO_SEM_SPREAD, (
        f"alvo {s.alvo} < custo {CUSTO_SEM_SPREAD}: atinge o alvo e perde")
    assert s.alvo >= PISO - 1e-9, f"alvo {s.alvo} abaixo do piso {PISO}"

def test_liquido_no_alvo_e_positivo() -> None:
    curta = 167_500.0 + FILTRO_ZIG + 5.0
    s = _sessao((167_500.0, curta))
    assert s.alvo is not None
    liquido = s.alvo - CUSTO_SEM_SPREAD
    assert liquido > 0, f"atingir o alvo rende {liquido:.2f} pts"

def test_piso_nao_encolhe_alvo_largo() -> None:
    s = _sessao((167_500.0, 167_650.0))
    assert s.alvo is not None, "fixture inválida"
    assert s.alvo > PISO, f"alvo largo {s.alvo} foi cortado para o piso {PISO}"

def test_piso_age_quando_o_alvo_bruto_e_pequeno(monkeypatch) -> None:
    import winbookcore.aplicacao.sessao as S

    monkeypatch.setattr(S, "FILTRO_ZIG", 2)
    s = SessaoA9()
    s.ativo = True
    ts = 1_765_300_000.0
    for _ in range(200):
        for preco in (167_500.0, 167_506.0):
            s.empurra(preco, ts)
            ts += 0.5
    s._zig = S.ZigZagIncremental(2)
    for m in s.mids_dia:
        s._alimenta_incremental(m)
    s._recalcula()

    assert s.alvo is not None, "fixture inválida: sem alvo"
    assert s.alvo >= PISO - 1e-9, (
        f"alvo {s.alvo} abaixo do piso {PISO}: sem o piso, a sessão "
        f"operaria um alvo que não paga o custo")

def test_piso_preserva_none() -> None:
    s = SessaoA9()
    assert s.alvo is None
