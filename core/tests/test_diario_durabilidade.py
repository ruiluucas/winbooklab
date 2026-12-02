"""Durabilidade do diário: atômico não é suficiente, tem de chegar ao disco.

POR QUE (02/12/2026 — ressalva do usuário)
    `os.replace` garante que quem lê vê o arquivo velho OU o novo. Não
    garante que os bytes chegaram ao DISCO: depois de `write`, eles estão no
    cache do kernel.

    Para o diário de intenções isso é o cenário que importa — o registro
    existe para sobreviver a um crash. Se ele só está em RAM quando a energia
    cai, não existe.

    Não é possível simular queda de energia num teste unitário. O que dá para
    provar é que a SINCRONIZAÇÃO É CHAMADA, na ordem certa, e que o arquivo
    final está inteiro. É o que estes testes fazem, com `os.fsync` espionado.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.intencao import Intencao  # noqa: E402
from winbookcore.infra.diario_intencoes import DiarioDeIntencoes  # noqa: E402


def _it(ticket="a"):
    return Intencao(
        id=f"a9-entrada-1796236117478-{ticket:0>6}", etapa="entrada",
        symbol="WINZ26", direcao=1, volume=1.0, preco_planejado=178000.0,
        criada_em=1796236117.478,
    )


def test_fsync_do_arquivo_e_do_diretorio_sao_chamados(tmp_path, monkeypatch):
    """A ordem importa: `fsync` do ARQUIVO antes do `os.replace`; o do
    DIRETÓRIO depois — ele é o que persiste a troca do nome."""
    eventos = []
    fsync_original = os.fsync
    replace_original = os.replace

    def espia_fsync(fd):
        # Distinguir arquivo de diretório pelo tipo do fd.
        try:
            st = os.fstat(fd)
            tipo = "dir" if (st.st_mode & 0o170000) == 0o040000 else "arq"
        except OSError:
            tipo = "?"
        eventos.append(f"fsync:{tipo}")
        return fsync_original(fd)

    def espia_replace(a, b):
        eventos.append("replace")
        return replace_original(a, b)

    monkeypatch.setattr(os, "fsync", espia_fsync)
    monkeypatch.setattr(os, "replace", espia_replace)

    d = DiarioDeIntencoes(tmp_path / "i.json")
    d.registrar(_it())

    assert "fsync:arq" in eventos, (
        "nao sincronizou o ARQUIVO — os bytes ficaram no cache do kernel e "
        "um crash perderia a intencao")
    assert "replace" in eventos
    assert "fsync:dir" in eventos, (
        "nao sincronizou o DIRETORIO — a troca do nome pode nao persistir")
    # ORDEM: arquivo -> replace -> diretorio
    assert (eventos.index("fsync:arq")
            < eventos.index("replace")
            < eventos.index("fsync:dir")), (
        f"ordem errada de durabilidade: {eventos}")


def test_arquivo_final_esta_integro(tmp_path):
    """JSON completo, não truncado."""
    d = DiarioDeIntencoes(tmp_path / "i.json")
    for t in ("a", "b", "c"):
        d.registrar(_it(t))

    dados = json.loads((tmp_path / "i.json").read_text(encoding="utf-8"))
    # Container desde 02/12/2026: o contador de seq acompanha as intencoes,
    # para o id nao depender de sorte entre reinicios.
    assert set(dados) == {"proximo_seq", "intencoes"}
    assert len(dados["intencoes"]) == 3
    assert {x["id"][-6:] for x in dados["intencoes"]} == {
        "00000a", "00000b", "00000c"}


def test_sem_sobra_de_temporario(tmp_path):
    d = DiarioDeIntencoes(tmp_path / "i.json")
    d.registrar(_it())
    sobras = [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert sobras == [], f"ficou temporario para tras: {sobras}"


def test_fsync_de_diretorio_falhando_nao_perde_o_registro(tmp_path, monkeypatch):
    """Alguns FS (rede, wsl) recusam `fsync` em diretório.

    Perder o arquivo por causa do fsync do diretório seria pior que o risco
    que ele cobre: o arquivo já está sincronizado nesse ponto.
    """
    fsync_original = os.fsync

    def fsync_que_recusa_dir(fd):
        st = os.fstat(fd)
        if (st.st_mode & 0o170000) == 0o040000:
            raise OSError(22, "Invalid argument")
        return fsync_original(fd)

    monkeypatch.setattr(os, "fsync", fsync_que_recusa_dir)

    d = DiarioDeIntencoes(tmp_path / "i.json")
    d.registrar(_it())                      # não deve levantar

    assert len(DiarioDeIntencoes(tmp_path / "i.json").todas()) == 1


def test_o_registro_e_legivel_por_outro_processo(tmp_path):
    """O ponto de tudo: um processo NOVO enxerga o que foi gravado."""
    DiarioDeIntencoes(tmp_path / "i.json").registrar(_it("x"))
    outro = DiarioDeIntencoes(tmp_path / "i.json")
    assert [i.id for i in outro.pendentes()] == [_it("x").id]
