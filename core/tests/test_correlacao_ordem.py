"""Correlação de ordem sem depender do `comment` da corretora.

POR QUE ESTES TESTES (02/12/2026 — ressalva do usuário)
    O `comment` NÃO é chave de idempotência: o broker pode truncar,
    reescrever ou simplesmente não preservar o campo no histórico. Se a única
    forma de reencontrar uma ordem fosse casar o texto, uma alteração no
    broker quebraria a busca EM SILÊNCIO — exatamente quando o sistema
    precisa saber se a ordem antiga executou.

    Cada teste abaixo é um jeito de o `comment` falhar.
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.dominio.correlacao import (  # noqa: E402
    ENC_AMBIGUA,
    ENC_NENHUMA,
    ENC_UNICA,
    correlaciona,
)
from winbookcore.dominio.intencao import Intencao  # noqa: E402

SIMB = "WINZ26"
MAGIC = 20261118
T0 = 1796236117.478


def _int(**kw):
    base = dict(id="a9-entrada-1796236117478-a3f1c9", etapa="entrada",
                symbol=SIMB, direcao=1, volume=1.0,
                preco_planejado=178000.0, criada_em=T0)
    base.update(kw)
    return Intencao(**base)


def _pos(**kw):
    base = dict(ticket=100, symbol=SIMB, magic=MAGIC, type=0, volume=1.0,
                time=int(T0) + 1, comment="a9-entrada-1796236117478-a3f1c9",
                price_open=178000.0, profit=0.0)
    base.update(kw)
    return base


# ------------------------------------------------ comment preservado
def test_comment_preservado_casa_direto():
    a = correlaciona(_int(), posicoes=[_pos()])
    assert a.tipo == ENC_UNICA and a.encontrada
    assert a.posicao["ticket"] == 100
    assert "comment" in a.motivo


# --------------------------------------- comment AUSENTE (o caso sério)
def test_sem_comment_casa_por_dados():
    """O broker apagou o `comment`. A ordem ainda tem de ser encontrada."""
    a = correlaciona(_int(), posicoes=[_pos(comment="")])
    assert a.tipo == ENC_UNICA, (
        "sem comment a ordem ficou invisivel — buscas posteriores falhariam "
        "em silencio")
    assert a.posicao["ticket"] == 100
    assert "janela" in a.motivo


def test_comment_TRUNCADO_pelo_broker_ainda_casa():
    """Limite de 31 chars: o broker corta o texto. Os dados seguem iguais."""
    a = correlaciona(_int(id="a9-entrada-1796236117478-a3f1c9"),
                     posicoes=[_pos(comment="a9-entrada-17962361")])
    assert a.tipo == ENC_UNICA


def test_comment_REESCRITO_ainda_casa():
    """Sem nenhum texto em comum: symbol/magic/direção/volume/janela bastam."""
    a = correlaciona(_int(), posicoes=[_pos(comment="Algo: outro texto")])
    assert a.tipo == ENC_UNICA


# ------------------------------------------------------------ ambigüidade
def test_duas_posicoes_iguais_e_ambiguo():
    """Não escolher 'a mais provável': com dinheiro, ambiguidade é informação."""
    a = correlaciona(_int(), posicoes=[
        _pos(ticket=1), _pos(ticket=2)])
    assert a.tipo == ENC_AMBIGUA
    assert a.candidatos == 2
    assert a.posicao is None, "escolheu uma das duas sem base para isso"


def test_dois_comments_iguais_e_ambiguo():
    a = correlaciona(_int(), posicoes=[_pos(ticket=1), _pos(ticket=2)])
    assert a.tipo == ENC_AMBIGUA


# ------------------------------------------------------------- janela
def test_posicao_muito_depois_nao_casa():
    """Fora da janela é outra ordem, não a nossa."""
    a = correlaciona(_int(), posicoes=[_pos(comment="", time=int(T0) + 3600)])
    assert a.tipo == ENC_NENHUMA


def test_relogio_do_broker_um_pouco_antes_ainda_casa():
    """Broker pode timestampar antes do nosso registro por latência de relógio.

    Aceitar só `ts >= base` perderia a ordem exatamente no caso em que os
    dois relógios não batem — que é comum.
    """
    a = correlaciona(_int(), posicoes=[_pos(comment="", time=int(T0) - 3)])
    assert a.tipo == ENC_UNICA


# ------------------------------- execução parcial (o próximo P0)
def test_execucao_parcial_casa_com_volume_menor():
    """O volume real pode ser MENOR que o pedido — é o caso que importa.

    Casar por igualdade de volume perderia justamente a execução parcial, e o
    sistema concluiria 'não executou' com posição aberta.
    """
    it = _int(volume=5.0)
    a = correlaciona(it, posicoes=[_pos(comment="", volume=2.0)])
    assert a.tipo == ENC_UNICA
    assert a.posicao["volume"] == 2.0


def test_volume_maior_que_o_pedido_nao_casa():
    """Volume acima do pedido não é nossa ordem — é outra (ou erro do broker)."""
    it = _int(volume=2.0)
    a = correlaciona(it, posicoes=[_pos(comment="", volume=5.0)])
    assert a.tipo == ENC_NENHUMA


# ------------------------------------------------------------- direção
def test_direcao_oposta_nao_casa():
    """Comprado quando pedimos venda é outra posição — não confundir."""
    a = correlaciona(_int(direcao=1), posicoes=[_pos(comment="", type=1)])
    assert a.tipo == ENC_NENHUMA


def test_venda_casa_com_type_1():
    a = correlaciona(_int(direcao=-1), posicoes=[_pos(comment="", type=1)])
    assert a.tipo == ENC_UNICA


# --------------------------------------------------- outro símbolo / magic
def test_outro_simbolo_nao_casa():
    a = correlaciona(_int(), posicoes=[_pos(comment="", symbol="WDOZ26")])
    assert a.tipo == ENC_NENHUMA


def test_outro_magic_nao_casa_quando_intencao_declara_magic():
    """`Intencao` não guarda `magic` (é atributo da conta, não da ordem).

    Quando alguém anexa o magic esperado à intenção, ele passa a filtrar —
    senão, symbol+direção+volume+janela decidem.
    """
    it = _int()
    it.magic = MAGIC
    a = correlaciona(it, posicoes=[_pos(comment="", magic=999)])
    assert a.tipo == ENC_NENHUMA


def test_sem_magic_na_intencao_o_casamento_usa_os_outros_campos():
    a = correlaciona(_int(), posicoes=[_pos(comment="", magic=999)])
    assert a.tipo == ENC_UNICA, (
        "sem magic declarado, os outros campos decidem — não se inventa "
        "um magic 0 que rejeita tudo")


# ------------------------------------------- aberta e fechada
def test_achada_no_historico_quando_ja_fechou():
    """Posição fechada não aparece em positions_get; o deal revela."""
    deals = [{"ticket": 900, "symbol": SIMB, "magic": MAGIC, "volume": 1.0,
              "time": int(T0) + 2, "entry": 0, "price": 178000.0}]
    a = correlaciona(_int(), posicoes=[], deals=deals)
    assert a.tipo == ENC_UNICA
    assert a.deal["ticket"] == 900
    assert "fechada" in a.motivo


def test_dois_deals_de_entrada_e_ambiguo():
    deals = [
        {"ticket": 1, "symbol": SIMB, "magic": MAGIC, "volume": 1.0,
         "time": int(T0) + 2, "entry": 0},
        {"ticket": 2, "symbol": SIMB, "magic": MAGIC, "volume": 1.0,
         "time": int(T0) + 3, "entry": 0},
    ]
    a = correlaciona(_int(), posicoes=[], deals=deals)
    assert a.tipo == ENC_AMBIGUA


def test_nada_encontrado_e_dito_explicitamente():
    a = correlaciona(_int(), posicoes=[], deals=[])
    assert a.tipo == ENC_NENHUMA
    assert a.posicao is None and a.deal is None
    assert a.motivo


# -------------------------------------------------- dados incompletos
def test_posicao_sem_campos_nao_quebra():
    a = correlaciona(_int(), posicoes=[{"ticket": 1}, None, "lixo"])
    assert a.tipo in (ENC_NENHUMA, ENC_AMBIGUA)
    assert isinstance(a.motivo, str)
