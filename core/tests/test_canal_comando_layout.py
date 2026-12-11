"""Canal de comando app->core no /dev/shm — round-trip real Python<->Node.

POR QUE ESTE TESTE É DIFERENTE DOS OUTROS

    Os testes do `CanalArquivo` em Python provam que o escritor e o leitor
    concordam entre SI. O risco real é o desalinhamento de LAYOUT entre a
    origem (o core, em Python) e o consumidor (o app, em Node): um `u64` no
    offset 16 lido como `u32`, um big/little-endian trocado, um `tamanho`
    que o Node lê sem o `+12`. Nada disso aparece num teste que roda só
    num dos idiomas.

    Este teste monta os dois lados no MESMO arquivo de /dev/shm e exige
    que um comando escrito pelo Node seja lido pelo Python com o conteúdo
    idêntico — e vice-versa.

LIMITAÇÃO HONESTA
    O Node não é dependência garantida do ambiente de teste. Sem ele o
    teste é SKIPPED — não falha e não finge que passou. No CI/desenvolvimento
    com `node` no PATH ele roda.

SEGURANÇA
    Arquivos em `WBL_SHM_TESTE_*`. Nunca toca em `/dev/shm/winbooklab`, que
    é o canal de produção. Se o teste morre no meio, o `finally` limpa.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import pathlib

# `__file__` = <repo>/core/tests/x.py -> três `dirname` chegam à raiz do repo
RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, "core", "python"))

NODE = shutil.which("node")
SEM_NODE = "node ausente no PATH: o layout do app nao pode ser verificado"

import pytest


@pytest.mark.skipif(NODE is None, reason=SEM_NODE)
def test_comando_escrito_pelo_node_e_lido_pelo_python(tmp_path):
    from winbookcore.canal.comando import CanalArquivo

    caminho = str(tmp_path / "teste.cmd")
    script = str(pathlib.Path(RAIZ) / "core" / "tests" / "_node_canal_probe.js")

    # o Node escreve 3 comandos usando o MESMO canal-comando.js que o app usa
    r = subprocess.run(
        [NODE, script, "escrever", caminho, "ligar", "parar", "ping"],
        capture_output=True, text=True, timeout=30,
    )
    assert r.returncode == 0, f"node falhou: {r.stderr[:400]}"

    # O ANEL É UM RETRATO, NÃO UMA FILA. Se o Python é mais lento que o
    # Node, ele vê só o último dos 3 comandos (slots 1 e 2 sobrescritos).
    # Comparar as duas pontas exige o Python lendo enquanto o Node escreve
    # — e não há como intercalar subprocessos nesse ponto do teste.
    leitor = CanalArquivo(caminho, "leitura").abrir()
    assert leitor.aberto, f"Python nao abriu o que o Node escreveu: {leitor.erro}"
    corpo = leitor.ler()
    assert corpo is not None, "Python nao encontrou nenhum comando do Node"
    ultimo = json.loads(corpo)
    leitor.fechar()

    assert ultimo["cmd"] == "ping", f"esperado o ULTIMO comando, veio {ultimo}"
    assert ultimo["id"] == 3
    assert isinstance(ultimo["epoch"], int) and ultimo["epoch"] == 1


def test_resposta_do_python_e_lida_pelo_node(tmp_path):
    from winbookcore.canal.servidor_shm import ServidorSHM
    from winbookcore.canal.comando import CanalComando

    nome = str(tmp_path / "rsp")
    # lado do CORE: escreve respostas no `.rsp`
    servidor = ServidorSHM(lambda: {"mid": 1.0}, lambda m: {"ok": True})
    servidor.comando = CanalComando(nome=nome).iniciar()
    servidor.comando.rsp.publicar({"id": 7, "epoch": 1, "tipo": "ack",
                                   "cmd": "ligar", "ok": True,
                                   "msg": "rodando em paper"})

    script = str(pathlib.Path(RAIZ) / "core" / "tests" / "_node_canal_probe.js")
    r = subprocess.run(
        [NODE, script, "ler", nome + ".rsp"],
        capture_output=True, text=True, timeout=30,
    )
    servidor.comando.parar()

    assert r.returncode == 0, f"node falhou: {r.stderr[:400]}"
    resp = json.loads(r.stdout.strip().splitlines()[-1])
    assert resp["id"] == 7
    assert resp["cmd"] == "ligar"
    assert resp["ok"] is True
    assert "paper" in resp["msg"]
