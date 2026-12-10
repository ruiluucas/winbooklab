from __future__ import annotations

import datetime as dt
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.dominio import calendario_sessao as C  # noqa: E402

def _quando(data: dt.date, hora: int, minuto: int = 0) -> dt.datetime:
    return dt.datetime.combine(data, dt.time(hora, minuto), tzinfo=C.TZ_B3)

TERCA = dt.date(2026, 12, 8)
SABADO = dt.date(2026, 12, 12)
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
    j = C.sessao_do_dia(TERCA, agora=_quando(TERCA, 19, 40))
    assert j.estado is C.Estado.POS_FECHAMENTO
    assert not j.contem(_quando(TERCA, 19, 40))

def test_fim_de_semana_nao_grava() -> None:
    j = C.sessao_do_dia(SABADO, agora=_quando(SABADO, 11, 0))
    assert j.estado is C.Estado.FIM_DE_SEMANA
    assert not j.estado.grava

def test_feriado_nao_grava_e_diz_qual() -> None:
    j = C.sessao_do_dia(NATAL, agora=_quando(NATAL, 10, 30))
    assert j.estado is C.Estado.FERIADO
    assert "Natal" in j.motivo
    assert not j.contem(_quando(NATAL, 10, 30))

def test_horario_da_ponte_tem_precedencia() -> None:
    j = C.sessao_do_dia(TERCA, agora=_quando(TERCA, 14, 0),
                        abre_ponte=dt.time(9, 0), fecha_ponte=dt.time(17, 0))
    assert j.fonte == "ponte"
    assert j.fecha == dt.time(17, 0)
    assert not j.contem(_quando(TERCA, 18, 0))

def test_nao_presume_horario_quando_a_tabela_nao_foi_verificada(
        monkeypatch) -> None:
    monkeypatch.setattr(C, "VERSAO_FERIADOS", 0)
    j = C.sessao_do_dia(TERCA, agora=_quando(TERCA, 10, 30))
    assert j.estado is C.Estado.DESCONHECIDA
    assert not j.estado.grava

def test_deve_gravar_devolve_motivo_sempre() -> None:
    ok, motivo = C.deve_gravar(_quando(TERCA, 10, 30))
    assert ok is True
    assert "aberta" in motivo

    ok, motivo = C.deve_gravar(_quando(TERCA, 20, 0))
    assert ok is False
    assert "pos_fechamento" in motivo

def test_tick_de_lapso_noturno_e_barrado() -> None:
    ok, motivo = C.deve_gravar(_quando(TERCA, 19, 40))
    assert ok is False, f"tick fora do pregão passou: {motivo}"

def test_feriado_de_le_a_tabela_versionada() -> None:
    assert C.feriado_de(NATAL) == "Natal"
    assert C.feriado_de(TERCA) is None

def test_tabela_de_feriados_tem_versao() -> None:
    assert C.VERSAO_FERIADOS >= 1
    assert C.FERIADOS, "tabela vazia: todo feriado passaria como pregão"
