"""Ponta a ponta: o servidor WS entrega Protobuf a quem pede o codec.

POR QUE ESTE TESTE EXISTE
    Os testes de `ponte_proto` provam a TRADUÇÃO. Este prova o CANAL: que
    `?codec=protobuf` realmente muda o frame que chega no socket, e que um
    cliente sem o parâmetro continua recebendo JSON.

    Sem isso, o código de serialização poderia estar perfeito e o servidor
    continuar mandando texto — o defeito clássico de "consertou a função,
    esqueceu a fiação".
"""
from __future__ import annotations

import asyncio
import os
import sys


RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.proto_gerado import ponte_proto as PP  # noqa: E402
from winbookcore.proto_gerado import winbook_pb2 as pb  # noqa: E402

ESTADO = {
    "ts": 1765300000.5, "mid": 167475.0, "bid": 167472.5, "ask": 167477.5,
    "spread": 5.0, "ladder": [[2, 167472.5, 120]],
    "zonas": [[167400.0, 167600.0]], "pernadas": 3, "alvo": 60.0, "stop": 25.0,
    "posicao": None, "trades": [], "stats": {"n": 0, "total": 0.0},
    "sigma": 1.23, "ponte": True, "ponte_estado": "ligada", "ativo": True,
    "modo": "paper", "ponte_erro": None, "agressao": [10, 20],
    "volAgressivo": {"compra": 1.0, "venda": 2.0},
    "volPorSegundo": [[1765300000, 10.5, 3.2]],
    "coleta": {}, "arquivo": {}, "motor": {}, "microestrutura": None,
    "erro": None, "risco": None, "sem_dado_s": 0.5,
}


def test_codec_do_caminho() -> None:
    """O parsing da query é o ponto onde a migração silenciosamente falha."""
    from winbookcore.servidor_ws import _codec_do_caminho

    assert _codec_do_caminho("/?codec=protobuf") == "protobuf"
    assert _codec_do_caminho("/?token=abc&codec=protobuf") == "protobuf"
    # Ausente = JSON. Cliente antigo NUNCA quebra por causa da migração.
    assert _codec_do_caminho("/") == "json"
    assert _codec_do_caminho("/?token=abc") == "json"
    assert _codec_do_caminho("/?codec=json") == "json"
    assert _codec_do_caminho(None) == "json"


def test_bytes_de_estado_decodificam_como_envelope() -> None:
    """O que o servidor emite tem de ser um Envelope válido, não um Estado solto."""
    bruto = PP.bytes_de_estado(ESTADO, 3, 1765300000000000000)
    env = pb.Envelope()
    env.ParseFromString(bruto)

    assert env.versao == PP.VERSAO_SCHEMA
    assert env.sequencia == 3
    assert env.estado.mid == ESTADO["mid"]
    assert env.estado.ladder[0].preco == 1674725


def test_distribui_separa_quem_pede_binario_de_quem_pede_json() -> None:
    """Um cliente de cada codec no mesmo servidor: cada um recebe o seu.

    É o cenário da migração controlada — app novo em Protobuf, cliente
    antigo em JSON, mesma sessão, mesmo instante.
    """
    from winbookcore.servidor_ws import ServidorWS

    class TransporteFalso:
        def __init__(self) -> None:
            self.recebido: list[tuple] = []

        def send(self, tipo, dado) -> None:  # noqa: ANN001
            self.recebido.append((tipo, dado))

    srv = ServidorWS.__new__(ServidorWS)  # sem abrir socket
    srv.clientes = set()
    srv._proto = set()
    srv.enviados = 0
    srv.erros_envio = 0

    t_json = TransporteFalso()
    t_proto = TransporteFalso()
    srv.clientes.add(t_json)
    srv.clientes.add(t_proto)
    srv._proto.add(t_proto)

    srv._distribui(ESTADO)

    assert len(t_json.recebido) == 1, "cliente JSON não recebeu nada"
    assert len(t_proto.recebido) == 1, "cliente Protobuf não recebeu nada"

    tipo_json, dado_json = t_json.recebido[0]
    tipo_proto, dado_proto = t_proto.recebido[0]

    # O JSON vai como TEXTO; o Protobuf como BINÁRIO. Trocar isso faz o app
    # tentar JSON.parse num buffer e desenhar nada, sem erro.
    from picows import WSMsgType
    assert tipo_json is WSMsgType.TEXT, tipo_json
    assert tipo_proto is WSMsgType.BINARY, tipo_proto

    env = pb.Envelope()
    env.ParseFromString(dado_proto)
    assert env.estado.mid == ESTADO["mid"]


def test_cliente_que_pede_json_nao_recebe_binario() -> None:
    """Se só há clientes JSON, o servidor não serializa Protobuf (custo zero)."""
    from winbookcore.servidor_ws import ServidorWS

    class TransporteFalso:
        def __init__(self) -> None:
            self.recebido: list[tuple] = []

        def send(self, tipo, dado) -> None:  # noqa: ANN001
            self.recebido.append((tipo, dado))

    srv = ServidorWS.__new__(ServidorWS)
    srv.clientes = set()
    srv._proto = set()
    srv.enviados = 0
    srv.erros_envio = 0

    t = TransporteFalso()
    srv.clientes.add(t)

    chamadas = {"proto": 0}
    original = srv._manda_frame_proto

    def conta(dados):  # noqa: ANN001
        chamadas["proto"] += 1
        return original(dados)

    srv._manda_frame_proto = conta  # type: ignore[method-assign]
    srv._distribui(ESTADO)

    assert chamadas["proto"] == 0, "serializou Protobuf sem ninguém pedir"
    assert len(t.recebido) == 1


