"""Confere que o campo `Arquivo` leva os contadores do gravador.

O defeito: o core publicava `{buffer, decisoes, descartados, gravados,
conectado}` em `stats()`, o schema só tinha `linhas/mb/caminho` (do desenho
antigo) e o app recebia o campo vazio — o painel mostrava "0" em Gravado e
"--" em Buffer/Descartados com o gravador ativo.
"""
from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "core" / "python"))

from winbookcore.proto_gerado import winbook_pb2 as pb  # noqa: E402
from winbookcore.proto_gerado.ponte_proto import bytes_de_estado, estado_para_dict  # noqa: E402


def _estado_com_arquivo() -> dict:
    return {
        "ts": 1763481600.5,
        "mid": 166000.5,
        "arquivo": {
            "buffer": 37,
            "decisoes": 4,
            "descartados": 2,
            "gravados": {"book": 1200, "tick": 880, "agregado": 60, "decisao": 0},
            "conectado": True,
            "erro": None,
        },
    }


def test_arquivo_atravessa_o_protobuf():
    d = _estado_com_arquivo()
    bytes_ = bytes_de_estado(d, 1, 1)
    env = pb.Envelope()
    env.ParseFromString(bytes_)
    a = env.estado.arquivo
    assert a.buffer == 37, f"buffer não chegou: {a}"
    assert a.decisoes == 4
    assert a.descartados == 2
    assert a.conectado is True
    assert dict(a.gravados) == {"book": 1200, "tick": 880, "agregado": 60,
                                "decisao": 0}, f"gravados: {dict(a.gravados)}"


def test_ida_e_volta_de_dict():
    d = _estado_com_arquivo()
    env = pb.Envelope()
    env.ParseFromString(bytes_de_estado(d, 1, 1))
    volta = estado_para_dict(env.estado)
    arq = volta.get("arquivo") or {}
    assert arq.get("buffer") == 37
    assert (arq.get("gravados") or {}).get("book") == 1200
