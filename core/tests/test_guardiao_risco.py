"""Guardião de risco ligado à corretora: P&L real, bloqueio e zeramento.

POR QUE MOCK DE CORRETORA, E NÃO DE MÉTODO (02/12/2026)
    Os defeitos que importam moram na INTERAÇÃO: P&L que não chega, ordem
    que não fecha, posição de outro robô aparecendo na lista. Testar
    `avaliar()` com um retrato pronto puliria justamente a fronteira onde o
    risco mora.

    O executor falso mantém uma "conta" que os testes estragam à vontade.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.aplicacao.guardiao_risco import (  # noqa: E402
    MAGIC_WINBOOKLAB,
    GuardiaoDeRisco,
)
from winbookcore.dominio.risco import LimitesRisco  # noqa: E402

SIMB = "WINZ26"


class Conta:
    """Corretora de mentira, com as três falhas que interessam."""

    def __init__(self, posicoes=None, offline=False, recusa_fechamento=False,
                 fecha=True, deals=None):
        self._abertas = list(posicoes or [])
        self.offline = offline
        self.recusa_fechamento = recusa_fechamento
        self.fecha = fecha
        self.ordens: list[dict] = []
        #: Deals FECHADOS do dia. `None` = "a ponte não respondeu" — e isso
        #: tem de ser diferente de lista vazia, que é "respondeu: nenhum".
        #: O guardião bloqueia quando não sabe o realizado.
        self._deals = deals if deals is not None else []

    def posicoes(self, symbol=None):
        if self.offline:
            return None            # "não sei"
        return [dict(p) for p in self._abertas]

    def negocios(self, de_epoch_s, ate_epoch_s, symbol=None):
        """Deals fechados. Offline -> None ('não sei'), não lista vazia."""
        if self.offline:
            return None
        return [dict(d) for d in self._deals]

    def enviar_dict(self, req):
        self.ordens.append(req)
        if self.recusa_fechamento:
            return {"retcode": 10016, "comment": "rejected"}
        if self.fecha:
            self._abertas = [p for p in self._abertas
                             if p["ticket"] != req.get("position")]
        return {"retcode": 10009, "comment": "done"}


def _guarda(conta, **lim):
    return GuardiaoDeRisco(conta, LimitesRisco(**lim) if lim else LimitesRisco(),
                           symbol=SIMB, intervalo_s=0.0)


def _pos(ticket=1, profit=-10.0, volume=1.0, magic=MAGIC_WINBOOKLAB,
         symbol=SIMB, tipo=0):
    return {"ticket": ticket, "profit": profit, "volume": volume,
            "magic": magic, "symbol": symbol, "type": tipo,
            "price_current": 178000.0}


# --------------------------------------------------------- P&L da corretora
def test_pnl_vem_da_corretora_nao_do_modelo():
    """O número exibido tem de ser o `profit` reportado, não o virtual."""
    conta = Conta([_pos(profit=-42.5)])
    g = _guarda(conta)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["resultado_dia_pts"] == -42.5
    assert d["pnl_confiavel"] is True


def test_pnl_indisponivel_bloqueia_e_nao_mostra_zero():
    """Nunca "0,00" quando não se sabe — é o pior número possível na tela."""
    conta = Conta([_pos(profit=-5.0)], offline=True)
    g = _guarda(conta)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["permitido"] is False
    assert d["pnl_confiavel"] is False
    assert "indisponivel" in d["motivo"]
    assert not d["zerar"], "zerou as cegas por falta de leitura"


# ---------------------------------------------------------------- limites
def test_perda_diaria_estourada_zera_e_confirma():
    conta = Conta([_pos(ticket=7, profit=-320.0)])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)

    assert d["zerar"] is True
    assert g.zeragem is not None
    assert g.zeragem["seguro"] is True, "nao confirmou a zeragem"
    assert conta._abertas == []


def test_perda_no_limite_exato_dispara():
    """`<=` e não `<`: no limite já operou o round-trip inteiro."""
    conta = Conta([_pos(profit=-300.0)])
    g = _guarda(conta, perda_dia_pts=300.0)
    assert g.avaliar(idade_dado_s=0.1)["zerar"] is True


def test_exposicao_acima_do_limite_zera():
    conta = Conta([_pos(ticket=1, volume=3.0), _pos(ticket=2, volume=3.0)])
    g = _guarda(conta, exposicao_max_contratos=4.0)
    d = g.avaliar(idade_dado_s=0.1)
    assert d["zerar"] is True
    assert conta._abertas == []


def test_dado_velho_bloqueia_sem_zerar():
    conta = Conta([_pos(profit=-10.0)])
    g = _guarda(conta)
    d = g.avaliar(idade_dado_s=10.0)
    assert d["permitido"] is False
    assert d["zerar"] is False
    assert conta._abertas, "fechou posicao por dado de mercado velho"


def test_posicao_sozinha_no_limite_de_perda_e_fechada():
    """Perda da posição fecha ELA, mesmo com o dia ainda saudável."""
    conta = Conta([_pos(ticket=9, profit=-130.0)])
    g = _guarda(conta, perda_dia_pts=300.0, perda_posicao_pts=120.0)
    g.avaliar(idade_dado_s=0.1)
    assert conta._abertas == []
    assert g.zeragem["seguro"] is True


# ---------------------------------------------------------------- escopo
def test_nao_zera_posicao_de_outro_robo():
    """Escopo `nosso`: a posição alheia fica. Fechar seria dano colateral.

    DOIS FILTROS, E O TESTE COBRE O SEGUNDO (02/12/2026)
        O guardião filtra por magic ao montar o retrato, e `zerar()` filtra
        de novo antes de mandar ordem. Remover só o primeiro deixava este
        teste VERDE: o P&L passava a somar a posição alheia (-200 + -400 =
        -600, estourando o limite), mas `zerar` ainda recebia a lista já
        filtrada e preservava a posição de fora.

        Por isso abaixo se verifica o estado FINAL: a alheia continua lá e
        a nossa não. E o teste seguinte crava a primeira defesa (o P&L).
    """
    conta = Conta([_pos(ticket=1, profit=-200.0, magic=MAGIC_WINBOOKLAB),
                   _pos(ticket=2, profit=-400.0, magic=999)])
    g = _guarda(conta, perda_dia_pts=300.0)
    g.avaliar(idade_dado_s=0.1)

    restantes = {p["ticket"] for p in conta._abertas}
    assert 1 not in restantes, "nao fechou a nossa"
    assert 2 in restantes, "fechou a posicao de outro robo"


def test_zerar_recebendo_lista_suja_preserva_o_de_fora():
    """A defesa do `zerar` sozinha — independente de quem montou a lista.

    Se algum dia o guardião passar a lista crua (refactor, mudança de
    escopo), o filtro de `zerar` tem de segurar. Aqui ele é exercitado
    direto, sem passar pelo retrato.
    """
    from winbookcore.aplicacao.emergencia import zerar

    abertas = [
        {"ticket": 1, "type": 0, "volume": 1.0, "magic": MAGIC_WINBOOKLAB,
         "symbol": SIMB, "price_current": 178000.0},
        {"ticket": 2, "type": 0, "volume": 1.0, "magic": 999,
         "symbol": SIMB, "price_current": 178000.0},
    ]
    estado = {1: True, 2: True}

    def enviar(req):
        estado[req["position"]] = False
        return {"retcode": 10009}

    def consultar():
        return [p for p in abertas if estado[p["ticket"]]]

    # `seguro` será False (sobrou a alheia fora do escopo? não: escopo filtra)
    r = zerar(abertas, enviar, consultar, magic=MAGIC_WINBOOKLAB,
              symbol=SIMB, escopo="nosso", tentativas=1,
              dorme=lambda _s: None)

    assert estado[1] is False, "nao fechou a nossa"
    assert estado[2] is True, "fechou a posicao de outro robo"
    assert r.seguro is True, (
        "com a nossa fechada, o escopo esta zerado — a alheia nao conta")


def test_pnl_considera_so_nosso_escopo():
    """P&L de outro robô não dispara o nosso kill switch."""
    conta = Conta([_pos(ticket=1, profit=-10.0),
                   _pos(ticket=2, profit=-900.0, magic=999)])
    g = _guarda(conta, perda_dia_pts=300.0)
    d = g.avaliar(idade_dado_s=0.1)
    assert d["resultado_dia_pts"] == -10.0
    assert d["permitido"] is True


# ------------------------------------------------------- falha na zeragem
def test_broker_recusa_zeragem_e_emergencia_segue_ativa():
    """O caso mais importante: nao declarar seguro com posicao viva."""
    conta = Conta([_pos(ticket=3, profit=-500.0)], recusa_fechamento=True)
    g = _guarda(conta, perda_dia_pts=300.0)
    g.avaliar(idade_dado_s=0.1)

    assert g.zeragem["seguro"] is False
    assert conta._abertas, "a posicao continua aberta"
    assert "NAO ZERADO" in g.zeragem["motivo"]


def test_ponte_cai_durante_zeragem_nao_declara_seguro():
    conta = Conta([_pos(ticket=4, profit=-500.0)])
    g = _guarda(conta, perda_dia_pts=300.0)

    original = conta.posicoes
    chamadas = {"n": 0}

    def cai_apos_primeira(symbol=None):
        chamadas["n"] += 1
        if chamadas["n"] > 1:
            return None            # ponte sumiu
        return original(symbol)

    conta.posicoes = cai_apos_primeira
    g.avaliar(idade_dado_s=0.1)

    assert g.zeragem["seguro"] is False
    assert "NAO CONFIRMADO" in g.zeragem["motivo"]


# --------------------------------------------------------- intervalo
def test_intervalo_respeitado_nao_consulta_toda_hora():
    """`positions_get` por tick seria carga inútil na ponte."""
    conta = Conta([_pos()])
    consultas = {"n": 0}
    orig = conta.posicoes

    def conta_consultas(symbol=None):
        consultas["n"] += 1
        return orig(symbol)

    conta.posicoes = conta_consultas
    g = GuardiaoDeRisco(conta, LimitesRisco(), symbol=SIMB, intervalo_s=1.0,
                        relogio=lambda: 100.0)

    assert g.talvez_avaliar(idade_dado_s=0.1) is True
    assert g.talvez_avaliar(idade_dado_s=0.1) is False   # dentro do intervalo
    assert consultas["n"] == 1


def test_estado_inicial_e_none_nao_permitido():
    """Antes da primeira avaliação não se sabe — e `None` não é 'liberado'."""
    g = GuardiaoDeRisco(Conta(), LimitesRisco(), symbol=SIMB)
    assert g.decisao is None
