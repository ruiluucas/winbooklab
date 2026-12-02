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
    ExecutorFalso, FonteFalsa, GravadorFalso, LeitorFalso, PontaFalsa,
    PublicadorFalso, snapshot, tick,
)
from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.decidir_entrada import DecidirEntrada  # noqa: E402
from winbookcore.aplicacao.ligar_ponta import LigarPonta, PontaDeMercado  # noqa: E402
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
    """Sessão aquecida com o dia real: 245 pernadas, alvo 100, stop 70.

    A ponta já está "ligada" porque é o que existe num core operando: o
    `main` abre a fonte no boot. Sem isso a sessão não decide nada — que é o
    ponto da mudança (antes, ligar a regra não ligava fonte nenhuma).
    """
    s = SessaoA9("WINZ26", modo=modo, relogio=relogio)
    s.aquecer(DIA["mids"])
    s.ponte = "ligada"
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
    """Book cruzado (bid >= ask) não ALIMENTA a sessão — mas é registrado.

    MUDANÇA DE CONTRATO (21/11/2026)
        Antes: `if not snap.valido: return False` saía ANTES de tocar no
        estado, então `n_snap` ficava 0 e o book de leilão nunca chegava ao
        banco. Isso apagava abertura e fechamento do dia.

        Agora: o snapshot ENTRA no estado (registro histórico e
        `em_leilao` observável), mas o mid NÃO vai para a sessão — durante
        leilão não se decide entrada.
    """
    estado = EstadoDeMercado("WINZ26")
    caso = ColetarSnapshot(estado, SessaoA9("WINZ26"))
    ruim = snapshot(172_305)
    ruim = type(ruim)(ts=ruim.ts, t_recv_ns=0, bid=200.0, ask=100.0,
                      ladder=ruim.ladder)
    assert caso.aplicar_snapshot(ruim) is False
    assert estado.n_snap == 1, "o snapshot é registrado mesmo em leilão"
    assert estado.n_leilao == 1
    assert len(estado.mids) == 0, "mas o mid de leilão não entra na janela"
    assert estado.snapshot is ruim, "e fica visível para gravação"
    # `valido` é a regra de domínio, testada sem infra:
    assert ruim.valido is False
    assert ruim.em_leilao is True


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
    """Falha de ordem não mata o loop — e o estado segue a CORRETORA.

    ESTE TESTE EXIGIA O BUG ANTES (auditoria 02/12/2026, achado #3)
        A primeira versão terminava com `assert s.posicao is not None`: a
        ordem falhou e o teste cravava que a sessão continuasse posicionada.

    MUDANÇA DE CONTRATO (02/12/2026, reconcilição real)
        `falhar=True` no dublê significa exceção no envio — resultado
        DESCONHECIDO, não "falhou". Para afirmar "não há posição" é preciso
        PERGUNTAR: aqui o executor responde `[]` (consultou, está vazio), e
        só então o estado é desfeito.
    """
    # `posicoes=[]`: a corretora confirmou que NÃO tem posição.
    ex = ExecutorFalso(falhar=True, posicoes=[], negocios=[])
    s = sessao_do_dia("real")
    caso = DecidirEntrada(s, executor=ex)
    forca_entrada(s, "compra")

    ev = caso.executar()                  # não levanta
    assert ev is not None and ev["evento"] == "entrada"
    assert "ponte caiu" in (s.ultimo_erro or "")
    # A corretora confirmou: não há posição. O estado virtual segue o fato.
    assert s.posicao is None, (
        "a corretora confirmou que nao ha posicao e a sessao ficou "
        "posicionada: o motor gerenciaria alvo, stop e P&L de fantasia.")
    assert "CONFIRMA" in (s.ultimo_erro or ""), (
        "o registro tem de dizer que a ausencia de posicao foi CONFIRMADA "
        "por consulta, nao presumida")


def test_caso_decidir_excecao_sem_consulta_nao_zera_a_posicao():
    """Sem consulta, exceção deixa o estado INDETERMINADO — nunca zerado.

    Diferente do teste acima: aqui o dublê não sabe consultar, então não há
    como saber se a corretora executou. Zerar seria inventar.
    """
    ex = ExecutorFalso(falhar=True)     # sem `posicoes` configurado
    s = sessao_do_dia("real")
    caso = DecidirEntrada(s, executor=ex)
    forca_entrada(s, "compra")

    ev = caso.executar()
    assert ev is not None and ev["evento"] == "entrada"
    assert s.posicao is not None, (
        "zerou a posicao sem conseguir perguntar a corretora — se ela "
        "executou, sobrou posicao fantasma")
    assert s.estado_indeterminado is not None


def test_caso_decidir_sem_pernadas_suficientes_nao_entra():
    s = SessaoA9("WINZ26")
    caso = DecidirEntrada(s, executor=ExecutorFalso())
    s.aquecer(DIA["mids"][:300])
    s.ligar("paper")
    s.empurra(172_305)
    s.empurra_tick(s._relogio(), +1)
    assert caso.executar() is None
    assert s.posicao is None


# -------------------------------------- caso de uso: LigarPonta (ligar = ponta)
def test_ponta_falsa_satisfaz_a_porta():
    assert isinstance(PontaFalsa(), PontaDeMercado)


def test_caso_ligar_abre_a_ponta_e_autoriza_a_regra():
    """Um comando, um efeito: fonte aberta E regra autorizada."""
    s = sessao_do_dia()
    s.parar()
    s.ponte = "desligada"
    ponta = PontaFalsa()
    r = TratarComando(s, LigarPonta(s, ponta)).executar({"cmd": "ligar", "modo": "paper"})
    assert r["ok"] is True, r
    assert ponta.chamadas == ["prepara", "iniciar"]
    assert s.ponte == "ligada" and s.ativo is True and s.modo == "paper"


def test_caso_parar_fecha_a_ponta_e_para_a_regra():
    s = sessao_do_dia()
    ponta = PontaFalsa()
    r = TratarComando(s, LigarPonta(s, ponta)).executar({"cmd": "parar"})
    assert r["ok"] is True
    assert ponta.chamadas == ["parar"]
    assert s.ponte == "desligada" and s.ativo is False


def test_caso_parar_duas_vezes_nao_fecha_de_novo():
    """App e encerramento do core chamam `parar`; o segundo é inofensivo."""
    s = sessao_do_dia()
    ponta = PontaFalsa()
    caso = TratarComando(s, LigarPonta(s, ponta))
    caso.executar({"cmd": "parar"})
    caso.executar({"cmd": "parar"})
    assert ponta.chamadas == ["parar"]


def test_caso_ponte_fora_nao_finge_que_ligou():
    s = sessao_do_dia()
    s.parar()
    s.ponte = "desligada"
    ponta = PontaFalsa(falhar=1)
    caso = TratarComando(s, LigarPonta(s, ponta))
    r = caso.executar({"cmd": "ligar", "modo": "paper"})
    assert r["ok"] is False and "refused" in r["msg"]
    assert s.ponte == "desligada", "ponte ficou presa em 'ligando'"
    assert s.ponte_erro and "refused" in s.ponte_erro
    assert s.ativo is False
    # a segunda tentativa (o laço do main tenta de novo) liga
    r2 = caso.executar({"cmd": "ligar", "modo": "paper"})
    assert r2["ok"] is True and s.ponte == "ligada" and s.ponte_erro is None


def test_caso_ligar_de_novo_com_ponta_ligada_nao_reabre_a_fonte():
    """O status já está ligado: ligar de novo só reautoriza o modo."""
    s = sessao_do_dia()
    s.ponte = "desligada"
    ponta = PontaFalsa()
    caso = TratarComando(s, LigarPonta(s, ponta))
    assert caso.executar({"cmd": "ligar", "modo": "paper"})["ok"] is True
    assert s.ativo is True
    s.parar()                       # ponta aberta, regra parada
    assert caso.executar({"cmd": "ligar", "modo": "paper"})["ok"] is True
    assert s.ativo is True, "ligar com a ponta no ar tem de reautorizar a regra"
    assert ponta.chamadas == ["prepara", "iniciar"]


def test_caso_real_sem_confirmo_nao_abre_conexao_nenhuma():
    """O cadeado vem antes do I/O: recusar não pode custar um RPC."""
    s = sessao_do_dia()
    s.parar()
    s.ponte = "desligada"
    ponta = PontaFalsa()
    r = TratarComando(s, LigarPonta(s, ponta)).executar({"cmd": "ligar", "modo": "real"})
    assert r["ok"] is False and "CONFIRMO" in r["msg"]
    assert ponta.chamadas == []
    assert s.ponte == "desligada" and s.modo == "paper"


def test_caso_real_com_confirmo_abre_a_ponta_e_autoriza_real():
    s = sessao_do_dia()
    s.parar()
    s.ponte = "desligada"
    ponta = PontaFalsa()
    r = TratarComando(s, LigarPonta(s, ponta)).executar(
        {"cmd": "ligar", "modo": "real", "confirmacao": "CONFIRMO"})
    assert r["ok"] is True and s.modo == "real" and s.ativo is True
    assert s.ponte == "ligada"


def test_caso_ligar_sem_ponta_montada_recusa_em_vez_de_fingir():
    s = SessaoA9("WINZ26")
    r = TratarComando(s).executar({"cmd": "ligar", "modo": "paper"})
    assert r["ok"] is False and "ponta" in r["msg"]
    assert s.ativo is False


def test_caso_ligar_busca_o_dia_antes_de_abrir_a_fonte():
    """Sem histórico na memória, `ligar` semeia o dia antes de começar a ler."""
    s = SessaoA9("WINZ26")
    ponta = PontaFalsa()
    lp = LigarPonta(s, ponta)
    pedidos = []

    def provedor():
        pedidos.append("historico")
        return DIA["mids"]

    lp.provedor = provedor
    assert lp.abrir("paper", None)["ok"] is True
    assert pedidos == ["historico"]
    assert len(s.pernadas) >= 1
    assert s.ativo is True


def test_caso_ligar_com_dia_na_memoria_nao_le_o_banco_de_novo():
    s = sessao_do_dia()
    s.ponte = "desligada"
    chamou = []
    lp = LigarPonta(s, PontaFalsa())
    lp.provedor = lambda: chamou.append(1) or []
    lp.abrir("paper", None)
    assert chamou == [], "religar com a ponta no ar duplicaria o dia"


def test_caso_historico_acrescenta_antes_do_dado_da_fita():
    """O histórico vai ANTES: metade do dia colada no fim seria salto de preço."""
    s = SessaoA9("WINZ26")
    s.empurra(150_000.0)
    s.empurra(150_100.0)
    s.aquecer([100_000.0, 100_100.0])
    assert list(s.mids_dia)[-2:] == [150_000.0, 150_100.0]
    assert list(s.mids_dia)[:2] == [100_000.0, 100_100.0]


def test_caso_autorizacao_pendente_espera_o_primeiro_dia():
    """Boot ligando a ponta a sistema: o ack vem antes de haver dia."""
    s = SessaoA9("WINZ26")
    ponta = PontaFalsa()
    lp = LigarPonta(s, ponta)
    r = lp.abrir("paper", None)
    assert r["ok"] is True and "aquecendo" in r["msg"]
    assert s.ponte == "ligada" and s.ativo is False
    assert lp.armar_pendente() is None       # ainda sem dia
    s.aquecer(DIA["mids"])
    assert lp.armar_pendente()["ok"] is True
    assert s.ativo is True and lp.armar_pendente() is None   # aplica uma vez


def test_caso_ponte_no_estado_do_contrato():
    """`ponte` sai BOOLEANA (o texto interno fica em `ponte_estado`)."""
    s = sessao_do_dia()
    assert s.estado()["ponte"] == "ligada"
    dados = montar_estado(snapshot(172_305), s.estado(), (0, 0), {}, {})
    assert dados["ponte"] is True and dados["ponte_estado"] == "ligada"
    s.ponte = "desligada"
    s.ponte_erro = "conexao 127.0.0.1:18812: refused"
    dados = montar_estado(snapshot(172_305), s.estado(), (0, 0), {}, {})
    assert dados["ponte"] is False
    assert dados["ponte_estado"] == "desligada"
    assert "refused" in dados["ponte_erro"]


# ------------------------------------------------- caso de uso: TratarComando
def test_caso_comando_real_sem_confirmacao_e_recusado_antes_do_io():
    s = sessao_do_dia()
    caso = TratarComando(s, LigarPonta(s, PontaFalsa()))
    r = caso.executar({"cmd": "ligar", "modo": "real"})
    assert r["ok"] is False and "CONFIRMO" in r["msg"]


def test_caso_comando_real_com_confirmo_liga():
    s = sessao_do_dia()
    s.parar()
    r = TratarComando(s, LigarPonta(s, PontaFalsa())).executar(
        {"cmd": "ligar", "modo": "real", "confirmacao": "CONFIRMO"})
    assert r["ok"] is True and s.modo == "real" and s.ativo is True


def test_caso_comando_parar_e_desconhecido():
    s = sessao_do_dia()
    s.parar()
    caso = TratarComando(s, LigarPonta(s, PontaFalsa()))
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
    dados = montar_estado(snapshot(172_305, ts=1000.0), s.estado(), (7, 3),
                          {"n_snap": 10, "n_tick": 4}, {"buffer": 0})

    for campo in ("ts", "mid", "ladder", "zonas", "pernadas", "alvo", "stop",
                  "posicao", "trades", "stats", "sigma"):
        assert campo in dados, f"campo {campo} ausente"
    # `agressao` = contagem (a regra usa); `volAgressivo` = volume (o bookmap).
    assert dados["agressao"] == [7, 3]
    assert dados["volAgressivo"] == {"compra": 0.0, "venda": 0.0}   # sem volume informado


def test_caso_agressao_do_bookmap_e_volume_e_a_da_regra_e_contagem():
    """Duas unidades diferentes: contagem decide, volume desenha."""
    s = SessaoA9("WINZ26")
    for _ in range(4):
        s.empurra_tick(1000.0, +1, 5.0)      # 4 negócios, 20 contratos
    s.empurra_tick(1000.0, -1, 3.0)          # 1 negócio, 3 contratos
    assert s.agressao() == (4, 1), "a regra conta NEGÓCIOS (A9 medido)"
    assert s.volume_agressao() == (20.0, 3.0), "o bookmap soma VOLUME"
    dados = montar_estado(snapshot(172_305), s.estado(), s.agressao(), {}, {},
                          volume_agressao=s.volume_agressao())
    assert dados["agressao"] == [4, 1]
    assert dados["volAgressivo"] == {"compra": 20.0, "venda": 3.0}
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
