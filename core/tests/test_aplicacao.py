"""Um teste por caso de uso, com dublês das portas.

PROVA QUE INTERESSA: a lógica roda **sem MT5, sem banco e sem WebSocket**.
Nenhum teste aqui abre socket, importa `rpyc`/`psycopg2`/`websockets` ou
toca em relógio real. Se algum dia precisar, a camada foi violada.

    cd core && python -m pytest tests/test_aplicacao.py -q
"""
import json
import os
import sys

import pytest

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))
sys.path.insert(0, AQUI)

from dubles import (  # noqa: E402
    ExecutorFalso, FonteFalsa, GravadorFalso, LeitorFalso, PublicadorFalso,
    snapshot, tick,
)
from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.decidir_entrada import DecidirEntrada  # noqa: E402
from winbookcore.aplicacao.publicar_estado import montar_estado  # noqa: E402
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.aplicacao.tratar_comando import TratarComando, valida_modo  # noqa: E402
from winbookcore.portas.fonte_mercado import FonteDeMercado  # noqa: E402
from winbookcore.portas.persistencia import (  # noqa: E402
    LeitorDeHistorico, RepositorioDeBook, RepositorioDeTrades,
)
from winbookcore.portas.saidas import ExecutorDeOrdem, PublicadorDeEstado  # noqa: E402

DIA = json.load(open(os.path.join(AQUI, "fixtures", "mids_dia_completo.json")))


def sessao_do_dia(modo="paper", relogio=None):
    """Sessão aquecida com o dia real: 245 pernadas, alvo 100, stop 70."""
    s = SessaoA9("WINZ26", modo=modo, relogio=relogio)
    s.aquecer(DIA["mids"])
    s.ligar(modo, "CONFIRMO" if modo == "real" else None)
    return s


def forca_entrada(s, disciplina="compra"):
    """Põe o mid na borda de uma zona com agressão suficiente (>=50 e 1.5x)."""
    lo, hi = s.zonas[0]
    t = s._relogio()
    if disciplina == "compra":
        for _ in range(90):
            s.empurra_tick(t, +1)
        for _ in range(25):
            s.empurra_tick(t, -1)
        s.empurra(hi)
        return hi
    for _ in range(25):
        s.empurra_tick(t, +1)
    for _ in range(90):
        s.empurra_tick(t, -1)
    s.empurra(lo)
    return lo


# --------------------------------------------------- os dublês respeitam as portas
def test_dubles_satisfazem_as_portas():
    """Sem `runtime_checkable`, a porta é só documentação. Aqui é conferida."""
    assert isinstance(FonteFalsa(), FonteDeMercado)
    assert isinstance(ExecutorFalso(), ExecutorDeOrdem)
    assert isinstance(PublicadorFalso(), PublicadorDeEstado)
    g = GravadorFalso()
    assert isinstance(g, RepositorioDeBook)
    assert isinstance(g, RepositorioDeTrades)
    assert isinstance(LeitorFalso(), LeitorDeHistorico)


# ----------------------------------------------------- caso de uso: ColetarSnapshot
def test_caso_coletar_snapshot_alimenta_estado_e_sessao():
    estado = EstadoDeMercado("WINZ26")
    s = SessaoA9("WINZ26")
    caso = ColetarSnapshot(estado, s)

    ok = caso.aplicar_snapshot(snapshot(172_305, ts=1000.0))
    caso.aplicar_tick(tick(1000.0, bid=172_300, ask=172_310, last=172_310))

    assert ok is True
    assert estado.n_snap == 1 and estado.n_tick == 1
    assert s.ultimo_mid == 172_305          # a sessão viu o mid no mesmo passo
    assert s.agressao() == (1, 0)           # last == ask => compra
    assert len(estado.snapshot.ladder) == 10


def test_caso_coletar_recusa_book_invalido():
    """Book cruzado (bid >= ask) não entra: é dado ruim, não sinal."""
    estado = EstadoDeMercado("WINZ26")
    caso = ColetarSnapshot(estado, SessaoA9("WINZ26"))
    ruim = snapshot(172_305)
    ruim = type(ruim)(ts=ruim.ts, t_recv_ns=0, bid=200.0, ask=100.0,
                      ladder=ruim.ladder)
    assert caso.aplicar_snapshot(ruim) is False
    assert estado.n_snap == 0
    # `valido` é a regra de domínio, testada sem infra:
    assert ruim.valido is False


def test_caso_coletar_agrega_por_segundo_e_drena():
    """O agregado era formato de tabela SQL dentro do coletor; agora é entidade."""
    estado = EstadoDeMercado("WINZ26")
    caso = ColetarSnapshot(estado, SessaoA9("WINZ26"))
    for ts in (1000.0, 1000.4, 1001.2):
        caso.aplicar_snapshot(snapshot(172_305, ts=ts))
    caso.aplicar_tick(tick(1000.5, 172_300, 172_310, 172_310, volume=7))

    prontos = caso.drenar_agregados(antes_de_seg=1001)
    assert len(prontos) == 1
    a = prontos[0]
    assert a.ts == 1000 and a.n_snap == 2
    assert a.vol_bid == 7               # compra agressiva do segundo
    assert a.nivel_bid > 0
    # drenado de novo, não vem nada (o dict não cresce para sempre)
    assert caso.drenar_agregados(antes_de_seg=1001) == []


def test_caso_coletar_repoe_agressao_sem_furar_o_encapsulamento():
    """Substitui o `motor._ticks.append(...)` que o main fazia por fora."""
    estado = EstadoDeMercado("WINZ26")
    s = SessaoA9("WINZ26")
    caso = ColetarSnapshot(estado, s)
    caso.aplicar_snapshot(snapshot(172_305, ts=1000.0))
    for _ in range(3):
        caso.aplicar_tick(tick(1000.0, 172_300, 172_310, 172_310))
    caso.repoe_agressao()
    assert s.agressao() == (3, 0)


# ------------------------------------------------------- caso de uso: DecidirEntrada
def test_caso_decidir_paper_nunca_chama_o_executor():
    ex = ExecutorFalso()
    s = sessao_do_dia("paper")
    caso = DecidirEntrada(s, executor=ex)
    forca_entrada(s, "compra")

    ev = caso.executar()
    assert ev["evento"] == "entrada"
    assert s.posicao is not None
    assert ex.chamadas == [], "paper mandou ordem — invariante violada"


def test_caso_decidir_real_envia_entrada_e_saida():
    ex = ExecutorFalso()
    s = sessao_do_dia("real")
    caso = DecidirEntrada(s, executor=ex)
    forca_entrada(s, "compra")
    caso.executar()
    assert [c[0] for c in ex.chamadas] == ["entrada"]

    s.empurra(s.posicao["entrada"] + s.posicao["alvo"] + 1)
    caso.executar()
    assert [c[0] for c in ex.chamadas] == ["entrada", "saida"]
    # 1 contrato por operação, direção certa
    assert all(c[2] == 1 for c in ex.chamadas)
    assert ex.chamadas[0][1] == 1


def test_caso_decidir_erro_de_ordem_nao_derruba_o_sinal():
    ex = ExecutorFalso(falhar=True)
    s = sessao_do_dia("real")
    caso = DecidirEntrada(s, executor=ex)
    forca_entrada(s, "compra")

    ev = caso.executar()                  # não levanta
    assert ev is not None and ev["evento"] == "entrada"
    assert "ponte caiu" in (s.ultimo_erro or "")
    assert s.posicao is not None          # a posição continua sendo gerida


def test_caso_decidir_sem_pernadas_suficientes_nao_entra():
    s = SessaoA9("WINZ26")
    caso = DecidirEntrada(s, executor=ExecutorFalso())
    s.aquecer(DIA["mids"][:300])
    s.ligar("paper")
    s.empurra(172_305)
    s.empurra_tick(s._relogio(), +1)
    assert caso.executar() is None
    assert s.posicao is None


# ------------------------------------------------------- caso de uso: TratarComando
def test_caso_comando_real_sem_confirmacao_e_recusado():
    s = sessao_do_dia()
    s.parar()
    caso = TratarComando(s)
    r = caso.executar({"cmd": "ligar", "modo": "real"})
    assert r["ok"] is False and "CONFIRMO" in r["msg"]
    assert s.modo == "paper" and s.ativo is False


def test_caso_comando_real_com_confirmo_liga():
    s = sessao_do_dia()
    s.parar()
    r = TratarComando(s).executar({"cmd": "ligar", "modo": "real",
                                   "confirmacao": "CONFIRMO"})
    assert r["ok"] is True and s.modo == "real" and s.ativo is True


def test_caso_comando_parar_e_desconhecido():
    s = sessao_do_dia()
    caso = TratarComando(s)
    assert caso.executar({"cmd": "parar"})["ok"] is True
    assert s.ativo is False
    assert caso.executar({"cmd": "explodir"})["ok"] is False


def test_valida_modo_rejeita_modo_inexistente():
    assert valida_modo({"modo": "yolo"})[0] is False
    assert valida_modo({"modo": "paper"}) == (True, "paper", None)


# ------------------------------------------------------- caso de uso: PublicarEstado
def test_caso_publicar_estado_monta_o_contrato_do_app():
    """Os campos que `app/renderer/nucleo/contrato.js` exige têm de estar aqui."""
    s = sessao_do_dia()
    s.empurra(DIA["mids"][-1])
    s.passo()
    dados = montar_estado(snapshot(172_305, ts=1000.0), s.estado(), s.agressao(),
                          {"n_snap": 10, "n_tick": 4}, {"buffer": 0})

    for campo in ("ts", "mid", "ladder", "zonas", "pernadas", "alvo", "stop",
                  "posicao", "trades", "stats", "sigma"):
        assert campo in dados, f"campo {campo} ausente"
    assert isinstance(dados["pernadas"], int), "pernadas é CONTAGEM, não lista"
    assert isinstance(dados["ts"], float), "ts em SEGUNDOS (float)"
    assert len(dados["ladder"]) == 10
    assert dados["ladder"][0][0] == 2, "bid primeiro (contrato do bookmap)"
    assert dados["ladder"][-1][0] == 1


def test_caso_publicar_estado_sem_snapshot_nao_quebra():
    dados = montar_estado(None, sessao_do_dia().estado(), (0, 0), {}, {},
                          relogio=lambda: 1_700_000_000.0)
    assert dados["mid"] is None and dados["ladder"] == []
    assert dados["ts"] == 1_700_000_000.0
    assert dados["spread"] is None


def test_caso_publicar_estado_e_serializavel_em_json():
    """O envelope vai por WebSocket: se não serializa, o app perde o frame."""
    dados = montar_estado(snapshot(172_305), sessao_do_dia().estado(),
                          (1, 0), {}, {})
    assert json.loads(json.dumps({"tipo": "estado", "dados": dados}))


# ------------------------------------------------ prova de ausência de infraestrutura
def test_casos_de_uso_nao_importam_infraestrutura():
    """O teste que garante o título deste arquivo, lendo a fonte."""
    import ast
    base = os.path.join(AQUI, "..", "python", "winbookcore", "aplicacao")
    proibidos = {"psycopg2", "rpyc", "websockets", "socket", "requests"}
    for nome in os.listdir(base):
        if not nome.endswith(".py"):
            continue
        arvore = ast.parse(open(os.path.join(base, nome), encoding="utf-8").read())
        for node in ast.walk(arvore):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name.split(".")[0] for a in node.names]
            elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
                mods = [node.module.split(".")[0]]
            assert not (set(mods) & proibidos), f"{nome} importa {mods}"
