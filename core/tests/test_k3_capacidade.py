"""K3 — `real` só liga com os DOIS cadeados; o painel mostra a capacidade.

DECISÃO DO DONO (03/12/2026)
    "Bloquear: `real` só liga com MT5_ALLOW_TRADING=1."
    "Mostrar no painel `real — SEM capacidade` (só publicar o estado)."

O DEFEITO (achado K3 da auditoria)
    `sessao.ligar("real", "CONFIRMO")` virava `modo="real"` sem consultar a
    capacidade. O adaptador recusava toda ordem (`MT5_ALLOW_TRADING != 1`),
    mas a aplicação mostrava `real`, o P&L virtual corria e
    `perdas_consecutivas` acumulava — estado de um domínio governando outro.

    Levantados 7 caminhos que entram em modo real; SEIS não consultavam a
    capacidade. Só o boot (`main.py:147`) tratava.

POR QUE `is False` E NÃO `if not`
    `None` = "não sei" (sessão sem adaptador: `research/`, testes de regra).
    Sem adaptador não existe ordem possível, então bloquear `None` não
    protege nada e quebraria a medição da regra em replay.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402

SIMB = "WINZ26"


def _sessao(capacidade) -> SessaoA9:
    s = SessaoA9(SIMB, modo="paper")
    s.capacidade_execucao = capacidade
    return s


# ─────────────────────────────────────── 1. o cadeado que faltava

def test_k3_real_sem_capacidade_e_recusado():
    s = _sessao(False)

    r = s.ligar("real", "CONFIRMO")

    assert r["ok"] is False, (
        "ligou em modo REAL sem MT5_ALLOW_TRADING=1 — o adaptador vai recusar "
        "toda ordem e a aplicação vai mentir que está operando")
    assert "MT5_ALLOW_TRADING" in r["msg"], r["msg"]


def test_k3_recusa_nao_altera_o_modo():
    s = _sessao(False)

    s.ligar("real", "CONFIRMO")

    assert s.modo == "paper", f"modo virou {s.modo!r} na recusa"
    assert s.ativo is False, "sessão ficou ATIVA mesmo com a recusa"


def test_k3_aviso_da_recusa_vai_para_a_tela():
    """O operador tem de ver POR QUE não ligou."""
    s = _sessao(False)

    s.ligar("real", "CONFIRMO")

    assert s.ultimo_erro, "recusou sem dizer nada"
    assert "MT5_ALLOW_TRADING" in s.ultimo_erro, s.ultimo_erro


# ─────────────────────────────────────────── 2. o contrapositivo

def test_k3_capacidade_ligada_permite_real():
    s = _sessao(True)

    r = s.ligar("real", "CONFIRMO")

    assert r["ok"] is True
    assert s.modo == "real"
    assert s.ativo is True


def test_k3_capacidade_desconhecida_nao_bloqueia():
    """`None` = sem adaptador = nenhuma ordem possível. Não é o K3."""
    s = _sessao(None)

    r = s.ligar("real", "CONFIRMO")

    assert r["ok"] is True, (
        "bloqueou `None` (não sei). `research/` e os testes de regra montam "
        "SessaoA9 sem adaptador e usam modo=real para medir em replay — sem "
        "adaptador não existe ordem, então bloquear não protege nada.")
    assert s.modo == "real"


def test_k3_paper_nao_exige_capacidade():
    """O cadeado é do modo real. Paper com capacidade desligada continua."""
    s = _sessao(False)

    r = s.ligar("paper")

    assert r["ok"] is True
    assert s.modo == "paper"


# ───────────────────────────────────── 3. CONFIRMO continua obrigatório

def test_k3_sem_confirmo_recusa_antes_de_olhar_capacidade():
    s = _sessao(True)

    r = s.ligar("real", None)

    assert r["ok"] is False
    assert "confirmacao" in r["msg"], r["msg"]


# ────────────────────────────────────────── 4. o contrato do painel

def test_k3_capacidade_aparece_no_estado_publicado():
    """Decisão do dono: mostrar `real — SEM capacidade` na tela."""
    s = _sessao(False)
    e = s.estado()

    assert "capacidade_execucao" in e, (
        "o painel não tem como mostrar que o modo real está sem capacidade: "
        f"campos publicados: {sorted(e)}")
    assert e["capacidade_execucao"] is False


def test_k3_capacidade_desconhecida_e_publicada_como_none():
    """`None` publicado como `None` — nunca como `False` nem como `True`."""
    e = _sessao(None).estado()
    assert e["capacidade_execucao"] is None
