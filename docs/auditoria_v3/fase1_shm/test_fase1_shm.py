"""Testes da Fase 1 (docs/SPEC_SHM.md) — modelo da spec + reproducao do protocolo atual.

Nao toca /dev/shm/winbooklab: cada teste usa arquivo exclusivo em tmp (pytest
tmp_path + uuid), com cleanup no teardown. Importa core/canal apenas em modo leitura
para reproduzir WBL-003/WBL-004 do protocolo atual.
"""
from __future__ import annotations

import importlib.util
import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from shm_model import (  # noqa: E402
    CABECALHO,
    PREFIXO_SLOT,
    EscritorSHM,
    LeitorSHM,
)

REPO = HERE.parents[2]
NODE_WORKER = HERE / "node_worker.js"
NODE_WRITER = HERE / "node_writer.js"
NODE_MODEL = HERE / "shm_model.js"


def _node_bin() -> str:
    return os.environ.get("WBL_NODE", "/usr/sbin/node")


def _run_node(args: list[str], timeout: float = 30.0) -> subprocess.CompletedProcess:
    return subprocess.run([_node_bin(), *args], capture_output=True, text=True,
                          timeout=timeout)


def _carrega(nome: str, caminho: Path):
    spec = importlib.util.spec_from_file_location(nome, caminho)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def shm_path(tmp_path: Path):
    """Arquivo SHM isolado (nunca /dev/shm/winbooklab), removido no teardown."""
    p = tmp_path / f"wbl_shm_{uuid.uuid4().hex}"
    yield p
    try:
        p.unlink()
    except FileNotFoundError:
        pass


# ---------------------------------------------------------------------------
# 1. Modelo da spec (shm_model.py): latest-value + atomicidade + contadores
# ---------------------------------------------------------------------------
def test_modelo_latest_value_apos_varios_frames(shm_path: Path) -> None:
    w = EscritorSHM(shm_path, n_slots=8, tamanho_slot=4096).abrir()
    for i in range(1, 20):
        w.publicar(f"estado:{i}".encode())
    w.fechar()
    leitor = LeitorSHM(shm_path)
    assert leitor.abrir()
    # primeira leitura: latest-value (seq 19); saltos nao contam a primeira
    assert leitor.ler() == b"estado:19"
    assert leitor.ler() is None  # nada novo
    st = leitor.stats()
    assert st["lidos"] == 1
    assert st["saltos"] == 0
    assert st["descartados"] == 0
    leitor.fechar()


def test_modelo_conta_sequencias_puladas_entre_leituras(shm_path: Path) -> None:
    w = EscritorSHM(shm_path, n_slots=8, tamanho_slot=4096).abrir()
    leitor = LeitorSHM(shm_path)
    w.publicar(b"a")
    assert leitor.abrir()
    assert leitor.ler() == b"a"
    for i in range(5):          # seq 2..6
        w.publicar(f"b{i}".encode())
    assert leitor.ler() == b"b4"     # seq 6
    st = leitor.stats()
    assert st["lidos"] == 2
    assert st["descartados"] == 0
    assert st["saltos"] == 4    # 2,3,4,5 puladas; 6 e a lida
    w.fechar()
    leitor.fechar()


def test_modelo_detecta_escrita_no_meio_sem_aceitar_rasgo(shm_path: Path) -> None:
    """Escrita do escritor entre o prefixo e a copia do corpo: a revalidacao
    pos-copia detecta G/seq_slot alterado, conta descartados e re-tenta; nunca
    devolve o corpo novo com a etiqueta velha."""
    w = EscritorSHM(shm_path, n_slots=2, tamanho_slot=4096).abrir()
    leitor = LeitorSHM(shm_path)
    w.publicar(b"corpo-1")
    assert leitor.abrir()
    assert leitor.ler() == b"corpo-1"
    w.publicar(b"corpo-2")      # seq 2, slot 1
    vistos = {"n": 0}

    def escrita_no_meio(marca):
        if marca != "pos_pre":
            return
        vistos["n"] += 1
        if vistos["n"] == 1:
            w.publicar(b"corpo-3")  # seq 3, slot 0 — reusa o alvo (seq 1)

    c = leitor.ler(checar_escrita_no_meio=escrita_no_meio)
    st = leitor.stats()
    assert vistos["n"] >= 1
    assert st["descartados"] >= 1
    assert c == b"corpo-3"  # re-tentativa le o novo G=3; nunca corpo-3 sob seq 2
    w.fechar()
    leitor.fechar()

def test_modelo_wrap_preserva_ultimo_snapshot(shm_path: Path) -> None:
    w = EscritorSHM(shm_path, n_slots=4, tamanho_slot=2048).abrir()
    for i in range(1, 11):
        w.publicar(f"s{i}".encode())
    w.fechar()
    leitor = LeitorSHM(shm_path)
    assert leitor.abrir()
    assert leitor.ler() == b"s10"
    assert leitor.stats()["saltos"] == 0
    leitor.fechar()


def test_modelo_arquivo_ausente(shm_path: Path) -> None:
    leitor = LeitorSHM(shm_path)
    assert not leitor.abrir()
    assert leitor.ler() is None
    assert leitor.erro


def test_modelo_cabecalho_invalido(tmp_path: Path) -> None:
    p = tmp_path / f"wbl_shm_{uuid.uuid4().hex}"
    try:
        p.write_bytes(b"\x00" * 128)
        leitor = LeitorSHM(p)
        assert not leitor.abrir()
        leitor.fechar()
    finally:
        p.unlink(missing_ok=True)


# ---------------------------------------------------------------------------
# 2. Interop Python <-> Node (mesmo layout via shm_model.js)
# ---------------------------------------------------------------------------
def test_node_le_escrita_python(shm_path: Path) -> None:
    w = EscritorSHM(shm_path, n_slots=8, tamanho_slot=4096).abrir()
    for i in range(1, 6):
        w.publicar(f"frame:{i}:python".encode())
    w.fechar()
    script = (
        "const {LeitorSHM}=require(process.argv[2]);"
        "const leitor=new LeitorSHM(process.argv[1]); if(!leitor.abrir()){"
        "console.log(JSON.stringify({erro:leitor.erro}));process.exit(0);}"
        "const c=leitor.ler();"
        "console.log(JSON.stringify({corpo:c?Buffer.from(c).toString():null,stats:leitor.stats()}));"
    )
    r = _run_node(["-e", script, str(shm_path), str(NODE_MODEL)])
    assert r.returncode == 0, r.stderr
    d = json.loads(r.stdout)
    assert d["corpo"] == "frame:5:python"
    assert d["stats"]["lidos"] == 1
    assert d["stats"]["saltos"] == 0


def test_python_le_escrita_node(shm_path: Path) -> None:
    r = _run_node([str(NODE_WRITER), str(shm_path), "7", "100"])
    assert r.returncode == 0, r.stderr
    leitor = LeitorSHM(shm_path)
    assert leitor.abrir()
    c = leitor.ler()
    assert c is not None and c.startswith(b"frame:7:")
    assert leitor.stats()["saltos"] == 0
    leitor.fechar()


# ---------------------------------------------------------------------------
# 3. Concorrencia real: Python escreve / Node le e Node escreve / Python le
# ---------------------------------------------------------------------------
_DRIVER_NODE = r"""
const fs = require('node:fs');
const {LeitorSHM} = require(process.argv[2]);
const leitor = new LeitorSHM(process.argv[1]);
if (!leitor.abrir()) { console.log(JSON.stringify({erro:leitor.erro})); process.exit(0); }
const corpos = [];
const t0 = Date.now();
let n = 0;
while (Date.now() - t0 < Number(process.argv[3])) {
  const c = leitor.ler();
  if (c) corpos.push(Buffer.from(c).toString());
  n += 1;
}
leitor.fechar();
console.log(JSON.stringify({stats:leitor.stats(), corpos, n}));
"""


def test_concorrente_python_escreve_node_le(shm_path: Path) -> None:
    w = EscritorSHM(shm_path, n_slots=8, tamanho_slot=4096).abrir()
    w.publicar(b"init")
    node = subprocess.Popen(
        [_node_bin(), "-e", _DRIVER_NODE, str(shm_path), str(NODE_MODEL), "900"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    time.sleep(0.05)
    for i in range(1, 400):
        w.publicar(f"py:{i}:{'y' * 200}".encode())
        if i % 20 == 0:
            time.sleep(0.001)
    w.fechar()
    out_s, err_s = node.communicate(timeout=20)
    assert node.returncode == 0, err_s
    d = json.loads(out_s)
    st = d["stats"]
    assert st["descartados"] >= 0
    for corpo in d["corpos"]:
        if corpo == "init":
            continue
        assert corpo.startswith("py:"), corpo
        _, seq_s, pad = corpo.split(":")
        assert int(seq_s) >= 1 and pad == "y" * 200, corpo


def test_concorrente_node_escreve_python_le(shm_path: Path) -> None:
    w = EscritorSHM(shm_path, n_slots=8, tamanho_slot=4096).abrir()
    w.publicar(b"init")
    w.fechar()
    proc = subprocess.Popen(
        [_node_bin(), str(NODE_WRITER), str(shm_path), "300", "200"],
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    leitor = LeitorSHM(shm_path)
    assert leitor.abrir()
    corpos = []
    deadline = time.time() + 30
    while time.time() < deadline:
        c = leitor.ler()
        if c is not None:
            corpos.append(c)
        if proc.poll() is not None:
            break
    proc.wait(timeout=10)
    leitor.fechar()
    for corpo in corpos:
        if corpo == b"init":
            continue
        assert corpo.startswith(b"frame:"), corpo
        seq_s, pad = corpo.decode().split(":")[1:]
        assert int(seq_s) >= 1 and pad == "x" * 200


# ---------------------------------------------------------------------------
# 4. Reproducao deterministica do protocolo ATUAL (WBL-003 / WBL-004)
# ---------------------------------------------------------------------------
def test_repro_wbl003_leitor_atual_aceita_rasgo(shm_path: Path) -> None:
    """WBL-003: o leitor atual (comando.py CanalArquivo.ler) le G=1 e o prefixo
    do slot 0, o escritor reusa o slot 0 com corpo de seq 3, o leitor copia o
    corpo novo e o devolve com etiqueta seq=1 — sem revalidar G apos a copia."""
    mod = _carrega("shm_atual", REPO / "core" / "canal" / "shm.py")
    mod_cmd = _carrega("comando_atual", REPO / "core" / "canal" / "comando.py")
    nome = f"wbl_cur_{uuid.uuid4().hex}"
    w = mod.CanalSHM(nome=nome, n_slots=2, tamanho_slot=4096,
                     dir_shm=str(shm_path.parent))
    w.abrir()
    try:
        w.publicar(b"corpo-1")            # seq 1, slot 0
        leitor = mod_cmd.CanalArquivo(w.caminho, "leitura")
        leitor.abrir()

        # --- interleaving deterministico: o leitor le G=1 e o prefixo do slot 0
        # (seq=1); antes da copia do corpo o escritor publica seq 2 (slot 1) e
        # seq 3 (slot 0 reusado). O leitor copia o corpo do slot 0 (corpo-3) e
        # o devolve como leitura da seq 1, sem revalidar G apos a copia.
        orig = mod_cmd.os.pread
        estado = {"n": 0}

        def pread_rasgado(fd, n, off):
            d = orig(fd, n, off)
            if estado["n"] == 0 and n == PREFIXO_SLOT.size and off == CABECALHO:
                estado["n"] += 1
                w.publicar(b"corpo-2")   # seq 2, slot 1
                w.publicar(b"corpo-3")   # seq 3, slot 0 reusado
            return d

        mod_cmd.os.pread = pread_rasgado
        try:
            corpo = leitor.ler()
        finally:
            mod_cmd.os.pread = orig
        # defeito: corpo de seq 3 entregue sob etiqueta seq 1 (leitor nao releu G)
        assert estado["n"] == 1
        assert corpo == b"corpo-3"
        leitor.fechar()
    finally:
        w.fechar()


def test_repro_wbl004_leitor_atual_nao_conta_saltos(shm_path: Path) -> None:
    """WBL-004: publicar N frames entre duas leituras. O leitor atual salta de
    1 para 6 sem contabilizar saltos (nem descartados)."""
    mod = _carrega("shm_atual2", REPO / "core" / "canal" / "shm.py")
    mod_cmd = _carrega("comando_atual2", REPO / "core" / "canal" / "comando.py")
    nome = f"wbl_cur_{uuid.uuid4().hex}"
    w = mod.CanalSHM(nome=nome, n_slots=8, tamanho_slot=4096,
                     dir_shm=str(shm_path.parent))
    w.abrir()
    try:
        leitor = mod_cmd.CanalArquivo(w.caminho, "leitura")
        leitor.abrir()
        w.publicar(b"a")
        assert leitor.ler() == b"a"
        leitor.consumir()
        for i in range(5):                # seq 2..6
            w.publicar(f"b{i}".encode())
        assert leitor.ler() == b"b4"
        assert not hasattr(leitor, "saltos")
        assert "saltos" not in leitor.stats()
        assert leitor.descartados == 0
        leitor.fechar()
    finally:
        w.fechar()


# ---------------------------------------------------------------------------
# 5. Contrato da SPEC contra o protocolo ATUAL (xfail documentado)
# ---------------------------------------------------------------------------
@pytest.mark.xfail(reason="WBL-003: leitor atual nao revalida seq apos copia "
                          "(comando.py:121-145, leitor-shm.js:67-105)",
                   strict=True)
def test_contrato_wbl003_falha_no_protocolo_atual(shm_path: Path) -> None:
    mod = _carrega("shm_atual3", REPO / "core" / "canal" / "shm.py")
    mod_cmd = _carrega("comando_atual3", REPO / "core" / "canal" / "comando.py")
    nome = f"wbl_cur_{uuid.uuid4().hex}"
    w = mod.CanalSHM(nome=nome, n_slots=2, tamanho_slot=4096,
                     dir_shm=str(shm_path.parent))
    w.abrir()
    try:
        w.publicar(b"corpo-1")
        leitor = mod_cmd.CanalArquivo(w.caminho, "leitura")
        leitor.abrir()
        orig = mod_cmd.os.pread
        estado = {"n": 0}

        def pread_rasgado(fd, n, off):
            d = orig(fd, n, off)
            if estado["n"] == 0 and n == PREFIXO_SLOT.size and off == CABECALHO:
                estado["n"] += 1
                w.publicar(b"corpo-2")
                w.publicar(b"corpo-3")
            return d

        mod_cmd.os.pread = pread_rasgado
        try:
            corpo = leitor.ler()
        finally:
            mod_cmd.os.pread = orig
        # Contrato da SPEC (I3): nunca corpo cuja etiqueta nao corresponde ao
        # dono real. corpo-3 pertence a seq 3; o leitor atual o entrega como
        # leitura da seq 1 -> violacao.
        assert corpo is None or corpo in (b"corpo-1", b"corpo-2", b"corpo-3")
        if corpo == b"corpo-3":
            raise AssertionError(
                "WBL-003: leitor atual aceitou corpo novo (corpo-3) com "
                "etiqueta antiga (seq=1)")
        leitor.fechar()
    finally:
        w.fechar()


@pytest.mark.xfail(reason="WBL-004: contador de saltos inexistente no leitor atual",
                   strict=True)
def test_contrato_wbl004_saltos_falha_no_protocolo_atual(shm_path: Path) -> None:
    mod = _carrega("shm_atual4", REPO / "core" / "canal" / "shm.py")
    mod_cmd = _carrega("comando_atual4", REPO / "core" / "canal" / "comando.py")
    nome = f"wbl_cur_{uuid.uuid4().hex}"
    w = mod.CanalSHM(nome=nome, n_slots=8, tamanho_slot=4096,
                     dir_shm=str(shm_path.parent))
    w.abrir()
    try:
        leitor = mod_cmd.CanalArquivo(w.caminho, "leitura")
        leitor.abrir()
        w.publicar(b"a")
        assert leitor.ler() == b"a"
        leitor.consumir()
        for i in range(5):
            w.publicar(f"b{i}".encode())
        assert leitor.ler() == b"b4"
        # contrato da SPEC (I4): saltos == 4 (seq 2..5 puladas)
        assert leitor.stats()["saltos"] == 4
        leitor.fechar()
    finally:
        w.fechar()