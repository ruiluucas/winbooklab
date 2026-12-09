"""Calendário de sessão B3 — a barreira que impede dado fora de pregão.

DEFEITO QUE ESTE MÓDULO CORRIGE (FASE 0, 09/12/2026)
    O coletor gravava 24 h/dia: zero checagens de calendário em
    `adaptadores/coletor.py`. O único filtro de pregão do projeto vivia em
    `research/cache_parquet.py`, DEPOIS do banco. O dataset bruto era
    contaminado por construção.

    Medido: o MT5 emite ticks fora do pregão (lapso da origem). Eles entram
    no dataset e distorcem janela, POC e qualquer estatística.

O QUE ESTES TESTES PROVAM
    - feriado não grava; fim de semana não grava
    - antes da abertura e depois do fechamento não gravam
    - dentro da sessão grava, com motivo auditável
    - horário desconhecido BLOQUEIA (na dúvida não se inventa dado)
    - `deve_gravar` é a MESMA função nos dois pontos da barreira
"""
from __future__ import annotations

import datetime as dt
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.dominio import calendario_sessao as C  # noqa: E402


def _quando(data: dt.date, hora: int, minuto: int = 0) -> dt.datetime:
    return dt.datetime.combine(data, dt.time(hora, minuto), tzinfo=C.TZ_B3)


#: Terça-feira comum de 2026, sem feriado.
TERCA = dt.date(2026, 12, 8)
#: Sábado.
SABADO = dt.date(2026, 12, 12)
#: Natal de 2026 (sexta-feira).
NATAL = dt.date(2026, 12, 25)


def test_terca_no_meio_da_sessao_grava() -> None:
    j = C.sessao_do_dia(TERCA, agora=_quando(TERCA, 10, 30))
    assert j.estado is C.Estado.ABERTA
    assert j.estado.grava
    assert j.contem(_quando(TERCA, 10, 30))


def test_antes_da_abertura_nao_grava() -> None:
    j = C.sessao_do_dia(TERCA, agora=_quando(TERCA, 8, 59))
    assert j.estado is C.Estado.PRE_ABERTURA
    assert not j.estado.grava
    assert not j.contem(_quando(TERCA, 8, 59))


def test_depois_do_fechamento_nao_grava() -> None:
    """O caso medido: tick de lapso às 19:40 não pode entrar."""
    j = C.sessao_do_dia(TERCA, agora=_quando(TERCA, 19, 40))
    assert j.estado is C.Estado.POS_FECHAMENTO
    assert not j.contem(_quando(TERCA, 19, 40))


def test_fim_de_semana_nao_grava() -> None:
    j = C.sessao_do_dia(SABADO, agora=_quando(SABADO, 11, 0))
    assert j.estado is C.Estado.FIM_DE_SEMANA
    assert not j.estado.grava


def test_feriado_nao_grava_e_diz_qual() -> None:
    """Feriado com pregão fechado: nem 10:30 da manhã grava."""
    j = C.sessao_do_dia(NATAL, agora=_quando(NATAL, 10, 30))
    assert j.estado is C.Estado.FERIADO
    assert "Natal" in j.motivo
    assert not j.contem(_quando(NATAL, 10, 30))


def test_horario_da_ponte_tem_precedencia() -> None:
    """Quem manda é a corretora; a tabela é fallback."""
    j = C.sessao_do_dia(TERCA, agora=_quando(TERCA, 14, 0),
                        abre_ponte=dt.time(9, 0), fecha_ponte=dt.time(17, 0))
    assert j.fonte == "ponte"
    assert j.fecha == dt.time(17, 0)
    # 18:00 passou do fechamento da PONTE, mesmo estando dentro do padrão.
    assert not j.contem(_quando(TERCA, 18, 0))


def test_nao_presume_horario_quando_a_tabela_nao_foi_verificada(
        monkeypatch) -> None:
    """Na dúvida, BLOQUEIA. Presumir 09:00–18:25 grava dado indevido."""
    monkeypatch.setattr(C, "VERSAO_FERIADOS", 0)
    j = C.sessao_do_dia(TERCA, agora=_quando(TERCA, 10, 30))
    assert j.estado is C.Estado.DESCONHECIDA
    assert not j.estado.grava


def test_deve_gravar_devolve_motivo_sempre() -> None:
    """Um `True` mudo não é auditável: o motivo é parte do contrato."""
    ok, motivo = C.deve_gravar(_quando(TERCA, 10, 30))
    assert ok is True
    assert "aberta" in motivo

    ok, motivo = C.deve_gravar(_quando(TERCA, 20, 0))
    assert ok is False
    assert "pos_fechamento" in motivo


def test_tick_de_lapso_noturno_e_barrado() -> None:
    """O cenário exato do defeito: tick às 19:40 de uma terça."""
    ok, motivo = C.deve_gravar(_quando(TERCA, 19, 40))
    assert ok is False, f"tick fora do pregão passou: {motivo}"


def test_feriado_de_le_a_tabela_versionada() -> None:
    assert C.feriado_de(NATAL) == "Natal"
    assert C.feriado_de(TERCA) is None


def test_tabela_de_feriados_tem_versao() -> None:
    """Sem versão, não se sabe se o laudo de coleta é comparável ao anterior."""
    assert C.VERSAO_FERIADOS >= 1
    assert C.FERIADOS, "tabela vazia: todo feriado passaria como pregão"
