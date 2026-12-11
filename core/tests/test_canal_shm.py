"""Canal SHM: servidor só-arquivo e a máquina de comando.

O QUE ESTE ARQUIVO PROVA

    1. `ServidorSHM` publica frames no arquivo e NÃO abre socket nenhum;
    2. o laço de comando executa o que o app escreveu e responde no `.rsp`;
    3. o `id`/`epoch` impede reexecução (o risco real: `ligar` em `real`
       duas vezes = posição dobrada, não um log sujo);
    4. `parar()` remove os três arquivos — um `stop` limpo não deixa anel
       órfão em /dev/shm para o próximo arranque confundir;
    5. com `WBL_CANAL=ws` o `PublicadorWS` escolhe o WebSocket antigo, que
       é o único caminho em que host/porta voltam a significar algo.

POR QUE `tmp_path`, NUNCA `/dev/shm` DE PRODUÇÃO

    Os testes usam `CanalArquivo`/`CanalComando` apontados para diretório
    temporário. O arquivo de produção é `/dev/shm/winbooklab`, e um teste
    que o tranca no meio apagaria o canal vivo do core.

`ServidorSHM` aceita `dir_shm`? Não — e por isso o teste monta os
`CanalArquivo` na mão para o item 3 e usa `WBL_SHM` (env) para o item 1.
"""
from __future__ import annotations

import asyncio
import json
import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RAIZ, "core", "python"))

from winbookcore.canal.comando import CanalArquivo, CanalComando  # noqa: E402
from winbookcore.canal.servidor_shm import ServidorSHM  # noqa: E402


# ────────────────────────────────────────── o anel, escritor contra leitor
def test_escritor_e_leitor_concordam_byte_a_byte(tmp_path):
    caminho = tmp_path / "anel"
    w = CanalArquivo(caminho, "escrita").abrir()
    l = CanalArquivo(caminho, "leitura").abrir()

    assert w.publicar({"cmd": "ligar", "id": 1}) is True
    assert l.ler() == b'{"cmd":"ligar","id":1}'
    l.consumir()
    assert l.ler() is None, "consumir tem de marcá-lo como lido"

    assert w.publicar(b'{"cmd":"parar"}') is True
    assert l.ler() == b'{"cmd":"parar"}'
    w.fechar()
    l.fechar()


def test_corpo_maior_que_o_slot_e_recusado_sem_corromper(tmp_path):
    caminho = tmp_path / "anel"
    w = CanalArquivo(caminho, "escrita", tamanho_slot=64).abrir()
    l = CanalArquivo(caminho, "leitura").abrir()
    assert w.publicar(b"x" * 200) is False
    assert w.descartados == 1
    # o anel continua utilizável depois do descarte
    assert w.publicar(b'{"ok":1}') is True
    assert l.ler() == b'{"ok":1}'
    w.fechar()
    l.fechar()


def test_leitor_em_arquivo_ausente_nao_explode(tmp_path):
    l = CanalArquivo(tmp_path / "nao-existe", "leitura").abrir()
    assert l.aberto is False
    assert l.erro == "arquivo ausente"
    assert l.ler() is None


# ───────────────────────────────────────────── o laço de comando
def _canal(tmp_path, nome="t"):
    base = tmp_path / nome
    return CanalComando(dir_shm=str(tmp_path), nome=nome)


def test_despachar_executa_e_responde_no_rsp(tmp_path):
    canal = CanalComando(dir_shm=str(tmp_path), nome="t").iniciar()
    app = CanalArquivo(tmp_path / "t.cmd", "escrita").abrir()
    leitor_rsp = CanalArquivo(tmp_path / "t.rsp", "leitura").abrir()

    recebidos = []
    app.publicar({"cmd": "ligar", "id": 1, "epoch": 100, "modo": "paper"})
    rsp = canal.despachar(lambda m: recebidos.append(m) or {"ok": True,
                                                           "msg": "rodando"})

    assert rsp is not None and rsp["cmd"] == "ligar" and rsp["ok"] is True
    assert recebidos == [{"cmd": "ligar", "id": 1, "epoch": 100,
                          "modo": "paper"}]
    lido = json.loads(leitor_rsp.ler())
    assert lido["id"] == 1 and lido["msg"] == "rodando"
    # nada mais a despachar
    assert canal.despachar(lambda m: {"ok": True}) is None

    app.fechar(); leitor_rsp.fechar(); canal.parar()


def test_id_repetido_nao_reexecuta(tmp_path):
    """O caso que importa: `ligar` em real não pode acontecer duas vezes."""
    canal = CanalComando(dir_shm=str(tmp_path), nome="t").iniciar()
    app = CanalArquivo(tmp_path / "t.cmd", "escrita").abrir()
    executados = []

    def tratar(m):
        executados.append(m["cmd"])
        return {"ok": True}

    app.publicar({"cmd": "ligar", "id": 1, "epoch": 100})
    assert canal.despachar(tratar) is not None

    # o app reescreve o MESMO comando (reabriu o canal e recomeçou o anel)
    app.publicar({"cmd": "ligar", "id": 1, "epoch": 100})
    assert canal.despachar(tratar) is None, "mesmo (epoch,id) tem de ser ignorado"
    assert executados == ["ligar"]

    # id maior, mesmo epoch: age
    app.publicar({"cmd": "parar", "id": 2, "epoch": 100})
    assert canal.despachar(tratar) is not None
    assert executados == ["ligar", "parar"]

    # epoch MAIOR (o app foi reiniciado): o id 1 de novo é comando novo
    app.publicar({"cmd": "ligar", "id": 1, "epoch": 200})
    assert canal.despachar(tratar) is not None
    assert executados == ["ligar", "parar", "ligar"]

    app.fechar(); canal.parar()


def test_comando_que_levanta_vira_ack_de_erro(tmp_path):
    canal = CanalComando(dir_shm=str(tmp_path), nome="t").iniciar()
    app = CanalArquivo(tmp_path / "t.cmd", "escrita").abrir()
    leitor_rsp = CanalArquivo(tmp_path / "t.rsp", "leitura").abrir()

    def explode(_m):
        raise RuntimeError("mt5 fora")

    app.publicar({"cmd": "ligar", "id": 1, "epoch": 1})
    rsp = canal.despachar(explode)
    assert rsp["ok"] is False and "mt5 fora" in rsp["msg"]
    assert json.loads(leitor_rsp.ler())["ok"] is False

    app.fechar(); leitor_rsp.fechar(); canal.parar()


def test_ping_nao_chega_ao_tratar(tmp_path):
    """`ping` é respondido aqui: não pode acordar o executor do MT5."""
    canal = CanalComando(dir_shm=str(tmp_path), nome="t").iniciar()
    app = CanalArquivo(tmp_path / "t.cmd", "escrita").abrir()
    chamadas = []
    app.publicar({"cmd": "ping", "id": 1, "epoch": 1})
    rsp = canal.despachar(lambda m: chamadas.append(m) or {"ok": True})
    assert rsp["tipo"] == "pong" and rsp["ok"] is True
    assert chamadas == []
    app.fechar(); canal.parar()


# ─────────────────────────────────────── servidor: arquivo, sem socket
def test_servidor_shm_publica_e_nao_abre_socket(tmp_path, monkeypatch):
    monkeypatch.setenv("WBL_SHM", str(tmp_path / "canal"))

    async def cenario():
        publicados = []

        def provedor():
            return {"mid": 1.0, "sequencia": len(publicados) + 1}

        servidor = ServidorSHM(provedor, lambda m: {"ok": True})
        await servidor.iniciar()
        try:
            # nenhuma porta aberta: `host`/`porta` nem existem no objeto
            assert servidor.host is None and servidor.porta is None
            await asyncio.sleep(0.4)           # deixa o push rodar
            l = CanalArquivo(tmp_path / "canal", "leitura").abrir()
            assert l.aberto
            corpo = l.ler()
            l.fechar()
            assert corpo is not None, "o push nao publicou nada"
            # é protobuf, não JSON: o contrato com o app é o mesmo Envelope
            # que o WebSocket antigo mandava (ver `servidor_ws._bytes_proto`)
            assert isinstance(corpo, bytes) and len(corpo) > 0
            st = servidor.stats()
            assert st["canal"] == "shm" and st["enviados"] >= 1
        finally:
            await servidor.parar()

    asyncio.run(cenario())


def test_servidor_shm_executa_comando_pela_loop(tmp_path, monkeypatch):
    monkeypatch.setenv("WBL_SHM", str(tmp_path / "canal"))

    async def cenario():
        executados = []
        servidor = ServidorSHM(lambda: {"mid": 1.0},
                               lambda m: executados.append(m["cmd"]) or
                               {"ok": True})
        await servidor.iniciar()
        app = CanalArquivo(tmp_path / "canal.cmd", "escrita").abrir()
        leitor_rsp = CanalArquivo(tmp_path / "canal.rsp", "leitura").abrir()
        try:
            app.publicar({"cmd": "parar", "id": 1, "epoch": 1})
            for _ in range(40):                     # ~2 s de polling
                await asyncio.sleep(0.05)
                resp = leitor_rsp.ler()
                if resp:
                    break
            assert executados == ["parar"], "a loop de comando nao despachou"
            assert json.loads(resp)["ok"] is True
        finally:
            app.fechar(); leitor_rsp.fechar()
            await servidor.parar()

    asyncio.run(cenario())


def test_parar_remove_os_arquivos(tmp_path, monkeypatch):
    """Um `stop` limpo não pode deixar anel órfão para o próximo arranque."""
    monkeypatch.setenv("WBL_SHM", str(tmp_path / "canal"))

    async def cenario():
        s = ServidorSHM(lambda: {"mid": 1.0}, lambda m: {"ok": True})
        await s.iniciar()
        # ESTADO e RESPOSTA o core cria. O `.cmd` NÃO: quem escreve comando
        # é o app (`EscritorCanal.abrir()`), e o core só lê quando existir.
        # Criar o `.cmd` aqui seria o core abrindo um canal que não é dele.
        assert (tmp_path / "canal").exists()
        assert (tmp_path / "canal.rsp").exists()
        assert not (tmp_path / "canal.cmd").exists(), (
            "o core não deve criar o arquivo em que o app escreve")
        assert s.comando.cmd.aberto is False
        assert s.comando.cmd.erro == "arquivo ausente"

        # o app sobe o lado dele: agora o core enxerga
        app = CanalArquivo(tmp_path / "canal.cmd", "escrita").abrir()
        s.comando._abre_lado_leitura_se_preciso()
        assert s.comando.cmd.aberto is True

        await s.parar()
        assert not (tmp_path / "canal").exists()
        assert not (tmp_path / "canal.rsp").exists()

    asyncio.run(cenario())


# ────────────────────────────────────────────── a fachada e o canal ws
def test_publicador_escolhe_shm_por_default(monkeypatch):
    from winbookcore.adaptadores.websocket import PublicadorWS
    monkeypatch.delenv("WBL_CANAL", raising=False)
    p = PublicadorWS(lambda: {"mid": 1.0}, lambda m: {"ok": True})
    assert p.canal == "shm"
    assert type(p._s).__name__ == "ServidorSHM"


def test_publicador_respeita_wbl_canal_ws(monkeypatch):
    from winbookcore.adaptadores.websocket import PublicadorWS
    monkeypatch.setenv("WBL_CANAL", "ws")
    p = PublicadorWS(lambda: {"mid": 1.0}, lambda m: {"ok": True},
                     host="127.0.0.1", porta=8765)
    assert p.canal == "ws"
    assert type(p._s).__name__ == "ServidorWS"
    assert p._s.porta == 8765


def test_tcp_nao_e_mais_um_canal(monkeypatch):
    """`WBL_CANAL=tcp` cai no SHM: o socket foi removido, não desligado.

    Se alguém reescrever a variável apontando para o TCP num deploy antigo,
    o efeito é rodar o canal por arquivo — que é o que existe — e não
    `ModuleNotFoundError` no boot.
    """
    from winbookcore.adaptadores.websocket import PublicadorWS
    monkeypatch.setenv("WBL_CANAL", "tcp")
    p = PublicadorWS(lambda: {"mid": 1.0}, lambda m: {"ok": True})
    assert p.canal == "shm"
