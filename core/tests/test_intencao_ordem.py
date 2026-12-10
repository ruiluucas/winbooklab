from __future__ import annotations

import json
import secrets
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "python"))

from winbookcore.dominio.intencao import (  # noqa: E402
    LIMITE_COMMENT,
    Intencao,
    novo_id,
)
from winbookcore.infra.diario_intencoes import DiarioDeIntencoes  # noqa: E402

def test_id_cabe_no_comment_do_mt5():
    for etapa in ("entrada", "saida"):
        for ms in (1796236117478, 1796236117479, 1, 9999999999999):
            i = novo_id(etapa, ms, "a3f1")
            assert len(i) <= LIMITE_COMMENT, (
                f"id de {len(i)} chars estoura o comment ({LIMITE_COMMENT}): {i}")

def test_id_e_unico_no_mesmo_milissegundo():
    ids = {novo_id("entrada", 1796236117478, secrets.token_hex(4))
           for _ in range(200)}
    assert len(ids) == 200, (
        f"colidiram {200 - len(ids)} de 200 com sufixo de 4 bytes — "
        f"a entropia do id está errada")

def test_id_ordena_no_tempo():
    a = novo_id("entrada", 1796236117000, "a3f1")
    b = novo_id("entrada", 1796236118000, "a3f1")
    assert a < b, "o id não ordena por tempo — dificulta achar a intenção"

def test_id_distingue_etapa():
    e = novo_id("entrada", 1796236117478, "a3f1")
    s = novo_id("saida", 1796236117478, "a3f1")
    assert e != s
    assert "-entrada-" in e and "-saida-" in s

def _intencao(etapa="entrada", estado="criada") -> Intencao:
    return Intencao(
        id=novo_id(etapa, 1796236117478, "a3f1"),
        etapa=etapa, symbol="WINZ26", direcao=1, volume=1.0,
        preco_planejado=178000.0, criada_em=1796236117.478, estado=estado,
    )

def test_intencao_sobrevive_ao_reinicio(tmp_path):
    arq = tmp_path / "intencoes.json"
    d1 = DiarioDeIntencoes(arq)
    it = _intencao()
    d1.registrar(it)

    d2 = DiarioDeIntencoes(arq)
    pend = d2.pendentes()
    assert [p.id for p in pend] == [it.id], (
        "intenção não sobreviveu ao reinício — posição pode ficar fantasma")

def test_estado_transita_e_sobrevive(tmp_path):
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)
    it = _intencao()
    d.registrar(it)
    it.transita("confirmada", retcode=10009, preco_exec=178002.0,
                volume_exec=1.0)
    d.atualizar(it)

    outra = DiarioDeIntencoes(arq)
    assert outra.pendentes() == [], "confirmada não é pendente"
    guardada = [x for x in outra.todas() if x.id == it.id][0]
    assert guardada.estado == "confirmada"
    assert guardada.preco_exec == 178002.0
    assert guardada.historico, "a transição não deixou rastro"

def test_indeterminada_continua_pendente(tmp_path):
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)
    it = _intencao(estado="indeterminada")
    d.registrar(it)
    assert [p.id for p in DiarioDeIntencoes(arq).pendentes()] == [it.id]

def test_arquivo_corrompido_nao_apaga_historico(tmp_path):
    arq = tmp_path / "i.json"
    arq.write_text('{"truncado": ', encoding="utf-8")

    d = DiarioDeIntencoes(arq)
    assert d.pendentes() == []
    quebrados = list(tmp_path.glob("*.quebrado.*"))
    assert quebrados, "o arquivo corrompido foi apagado em vez de preservado"

def test_escrita_e_atomica(tmp_path):
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)
    for _ in range(3):
        d.registrar(_intencao())
    assert not (tmp_path / "i.tmp").exists()
    dados = json.loads(arq.read_text(encoding="utf-8"))
    assert set(dados) == {"proximo_seq", "intencoes"}
    assert dados["proximo_seq"] >= 1
    assert len(dados["intencoes"]) == 3

def test_teto_de_intencoes(tmp_path):
    arq = tmp_path / "i.json"
    d = DiarioDeIntencoes(arq)
    for _ in range(30):
        d.registrar(_intencao())
    from winbookcore.infra.diario_intencoes import MAX_INTENCOES

    dados = json.loads(arq.read_text(encoding="utf-8"))
    assert len(dados) <= MAX_INTENCOES
