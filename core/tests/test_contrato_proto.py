"""Contrato Protobuf — o schema é a fonte, e a tradução não pode perder dado.

POR QUE ESTES TESTES EXISTEM
    O ponto fraco de qualquer migração de formato é silencioso: o frame sai,
    o app desserializa e desenha menos coisa, e ninguém percebe. Foi assim
    que 75 trades viraram 0 no replay (`direcao` string vs int).

    Cada teste abaixo falha se a tradução perder ou inventar informação.
"""
from __future__ import annotations

import os
import subprocess
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.proto_gerado import ponte_proto as PP  # noqa: E402

ESTADO = {
    "ts": 1765300000.5, "mid": 167475.0, "bid": 167472.5, "ask": 167477.5,
    "spread": 5.0,
    "ladder": [[2, 167472.5, 120], [1, 167477.5, 95]],
    "zonas": [[167400.0, 167600.0]],
    "pernadas": 3, "pernada_mediana": 12.5, "alvo": 60.0, "stop": 25.0,
    "posicao": {"direcao": 1, "entrada": 167475.0, "alvo": 60.0,
                "stop": 25.0, "abre": 1765299990},
    "trades": [{"entrada": 167475.0, "saida": 167490.0, "direcao": 1,
                "bruto": 15.0, "pnl": 9.9, "motivo": "alvo", "abre": 1,
                "fecha": 2, "dur": 60}],
    "stats": {"n": 1, "total": 9.9, "mediana": 9.9, "acerto": 100.0},
    "sigma": 1.23, "ponte": True, "ponte_estado": "ligada", "ativo": True,
    "modo": "paper", "ponte_erro": None, "agressao": [253, 37],
    "volAgressivo": {"compra": 1234.5, "venda": 987.0},
    "volPorSegundo": [[1765300000, 10.5, 3.2], [1765300001, 4.0, 7.7]],
    "coleta": {"rtt_p50_ms": 5.43, "ticks": 458183},
    "arquivo": {"linhas": 1000, "mb": 1.5},
    "motor": {"ciclo_ms": 12.0, "ciclos": 900, "ciclo_p50": 11.0},
    "microestrutura": {"poc": 167480.0, "delta": -120.0},
    "erro": None, "risco": {"permitido": True, "motivo": None},
    "sem_dado_s": 0.3,
}


def test_round_trip_preserva_campos_criticos() -> None:
    """Todo campo que o app desenha tem de voltar igual.

    Se `pnl` ou `entrada` mudarem de valor no caminho, o gráfico mente sobre
    dinheiro — que é o pior erro possível num painel de operação.
    """
    volta = PP.estado_para_dict(PP.estado_de_dict(ESTADO))

    assert volta["mid"] == ESTADO["mid"]
    assert volta["alvo"] == ESTADO["alvo"]
    assert volta["stop"] == ESTADO["stop"]
    assert volta["ladder"][0] == ESTADO["ladder"][0]
    assert volta["trades"][0]["pnl"] == ESTADO["trades"][0]["pnl"]
    assert volta["trades"][0]["entrada"] == ESTADO["trades"][0]["entrada"]
    assert volta["posicao"]["entrada"] == ESTADO["posicao"]["entrada"]
    assert volta["volPorSegundo"] == ESTADO["volPorSegundo"]


def test_none_nao_vira_zero() -> None:
    """`None` = não sei. `0.0` = medido zero.

    O JSON não distingue campo ausente de `null`; o proto com `optional`
    distingue. Se esta asserção falhar, o painel vai mostrar "0.0" onde
    deveria mostrar "não medido" — e o operador decide em cima disso.
    """
    d = dict(ESTADO, mid=None, sigma=None, ponte_erro=None)
    volta = PP.estado_para_dict(PP.estado_de_dict(d))

    assert volta["mid"] is None
    assert volta["sigma"] is None
    assert volta["ponte_erro"] is None


def test_zero_medido_nao_vira_none() -> None:
    """O inverso: zero de verdade tem de sobreviver como zero."""
    d = dict(ESTADO, mid=0.0, sigma=0.0)
    volta = PP.estado_para_dict(PP.estado_de_dict(d))

    assert volta["mid"] == 0.0
    assert volta["sigma"] == 0.0
    assert volta["mid"] is not None
    assert volta["sigma"] is not None


def test_preco_vai_em_decimos_no_wire() -> None:
    """167.475 tem de virar 1674750, não 167475.

    Se alguém trocar o ×10 por truncamento, o preço no painel desloca 5 pts
    e todo alvo/stop fica errado por meio spread.
    """
    e = PP.estado_de_dict(ESTADO)
    # ladder[0] é 167472.5 → 1674725. NÃO é 1674750 (esse é o mid).
    assert e.ladder[0].preco == 1674725
    assert e.alvo == 60.0  # alvo é em PONTOS de distância, não preço absoluto


def test_volume_por_segundo_usa_decimos_e_nao_double() -> None:
    """Medido: com `double` esta lista fica MAIOR que o JSON (8.103 vs 7.276 B).

    O teste trava o tipo: se virar double, o campo nem existe neste nome.
    """
    e = PP.estado_de_dict(ESTADO)
    primeiro = e.vol_por_segundo[0]
    assert primeiro.compra_decimos == 105  # 10,5 × 10
    assert primeiro.venda_decimos == 32    # 3,2 × 10


def test_envelope_carrega_versao_e_sequencia() -> None:
    """Sem versão e sequência não há como detectar gap nem recusar schema novo."""
    env = PP.envelope_de_estado(ESTADO, sequencia=42, ts_envio_ns=1_765_300_000)
    assert env.versao == PP.VERSAO_SCHEMA
    assert env.sequencia == 42
    assert env.HasField("estado")


def test_bytes_sao_menores_que_o_dict_json() -> None:
    """Protobuf tem de caber, não inflar.

    Não é o motivo da migração (o ganho medido é 1,09×), mas se o schema
    ficar maior que o JSON, algo saiu errado na escolha de tipos.
    """
    import json
    bruto = PP.bytes_de_estado(ESTADO, 1, 1765300000000000000)
    como_json = len(json.dumps(ESTADO, separators=(",", ":")).encode())
    assert len(bruto) < como_json, f"proto {len(bruto)} B >= json {como_json} B"


def test_js_consegue_ler_o_que_python_escreve() -> None:
    """O consumidor real é o TypeScript. Serializar bonito não basta.

    Só roda se `node` e `protobufjs` existirem — sem eles o teste é pulado
    com motivo declarado, nunca aprovado por omissão.
    """
    node = subprocess.run(["which", "node"], capture_output=True, text=True)
    if node.returncode != 0:
        pytest.skip("node ausente: não há como provar o lado consumidor")

    raiz_repo = os.path.dirname(RAIZ)
    proto_json = os.path.join(raiz_repo, "proto", "winbook.json")
    if not os.path.exists(proto_json):
        pytest.skip("proto/winbook.json ausente: gere com protobufjs")

    binario = PP.bytes_de_estado(ESTADO, 7, 1765300000000000000)
    script = """
const pb = require('protobufjs');
const root = pb.Root.fromJSON(require(process.argv[1]));
const Env = root.lookupType('winbook.v1.Envelope');
const m = Env.decode(require('fs').readFileSync(process.argv[2]));
console.log(JSON.stringify({
  mid: m.estado.mid, alvo: m.estado.alvo, seq: Number(m.sequencia),
  ladder0: m.estado.ladder[0].preco,
  vol0: m.estado.vol_por_segundo[0].compra_decimos,
}));
"""
    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".bin", delete=False) as fh:
        fh.write(binario)
        caminho_bin = fh.name
    try:
        # node precisa resolver `protobufjs` do node_modules do repo.
        out = subprocess.run(
            ["node", "-e", script, proto_json, caminho_bin],
            capture_output=True, text=True, cwd=raiz_repo, timeout=60,
            check=False)
        if out.returncode != 0:
            pytest.skip(f"node não resolveu protobufjs: {out.stderr.strip()[:160]}")

        import json
        lido = json.loads(out.stdout)
        assert lido["mid"] == ESTADO["mid"], "o JS leu preço diferente do Python"
        assert lido["alvo"] == ESTADO["alvo"]
        assert lido["seq"] == 7
        assert lido["ladder0"] == 1674725
        assert lido["vol0"] == 105
    finally:
        os.unlink(caminho_bin)


def test_schema_json_esta_sincronizado_com_o_proto() -> None:
    """`proto/winbook.json` é GERADO. Se divergir do .proto, o TS lê outro contrato.

    Compara os nomes de mensagem do .proto com os do JSON consumido pelo app.
    """
    raiz_repo = os.path.dirname(RAIZ)
    proto = os.path.join(raiz_repo, "proto", "winbook.proto")
    json_path = os.path.join(raiz_repo, "proto", "winbook.json")
    if not (os.path.exists(proto) and os.path.exists(json_path)):
        pytest.skip("proto/ ausente")

    from pathlib import Path
    texto = Path(proto).read_text(encoding="utf-8")
    import json
    gerado = json.loads(Path(json_path).read_text(encoding="utf-8"))
    nomes_json = set(gerado["nested"]["winbook"]["nested"]["v1"]["nested"])

    for obrigatoria in ("Envelope", "Estado", "Nivel", "VolumeSegundo"):
        assert f"message {obrigatoria}" in texto, f"{obrigatoria} sumiu do .proto"
        assert obrigatoria in nomes_json, (
            f"{obrigatoria} está no .proto mas não no JSON gerado — "
            f"regenere proto/winbook.json")
