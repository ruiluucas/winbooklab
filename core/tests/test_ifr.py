"""Candle de 1 minuto + IFR de Wilder — a regra pura e os seus modos de falha.

O QUE ESTE ARQUIVO PROVA (e não só exercita)
    1. atualização intraminuto: o `last` corrente move o IFR antes do minuto
       fechar, e `ifr_atual() != ifr_fechado()` enquanto o candle abre;
    2. `last <= 0` descartado — não vira 0 no OHLC;
    3. tick retroativo descartado — o passado não reescreve candle fechado,
       que é o caso real da recuperação de buraco (`coletor.py:875`);
    4. o veto de COMPRA/VENDA por IFR, com as três bordas que enganam:
       `ifr is None` (aquecimento passa), igualdade não bloqueia, e
       `periodo` candles fechados ainda NÃO bastam (precisa `periodo+1`
       fechamentos, porque são os DELTAS que o Wilder mede).

A REFERÊNCIA NUMÉRICA
    `test_wilder_bate_com_calculo_manual` monta uma série de fechamentos com
    ganho e perda conhecidos e confere o IFR contra a conta feita à mão
    (fórmula do Wilder escrita no próprio teste). Se a implementação deriva
    para média simples, este teste falha.
"""
from __future__ import annotations

import os
import sys

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "python"))

from winbookcore.dominio.ifr import (  # noqa: E402
    AgregadorIFR,
    bloqueia_por_ifr,
)

#: 10:00:00 de um dia qualquer, epoch em segundos (UTC). Múltiplo de 60 de
#: propósito: o `minuto` do agregador é `int(ts)//60*60`, então um `T0`
#: desalinhado faria `T0 + 1 min` cair em outro balde e o teste mentiria.
T0 = 1_796_004_000
assert T0 % 60 == 0


def _sobe(ag: AgregadorIFR, minuto: int, precos: list[float]) -> None:
    """Um minuto inteiro: vários ticks dentro do mesmo minuto."""
    base = T0 + minuto * 60
    for k, p in enumerate(precos):
        ag.empurra(base + k, p)


# ─────────────────────────────────────────────────────── atualização intraminuto
def test_atualizacao_intraminuto_mexe_o_ohlc_sem_fechar_candle():
    ag = AgregadorIFR()
    _sobe(ag, 0, [100, 103, 98, 101])
    c = ag.candle_atual()
    assert (c.abre, c.maxima, c.minima, c.fecha) == (100, 103, 98, 101)
    assert ag.n_fechados == 0, "o candle de 10:00 ainda não fechou"
    assert ag.candle_atual().minuto == T0 + 0


def test_ifr_atual_usa_o_last_do_candle_em_formacao():
    """O candle aberto compõe o OHLC a cada tick; o IFR espera o fechamento.

    Escolha explícita (ver `ifr.py::ifr_atual`): o delta do candle em
    formação NÃO entra na suavização, porque `close - close_anterior` cobra
    o interior do candle duas vezes. O que ESTE teste trava é a outra
    metade do contrato: o agregador acompanha o `last` a cada tick, então o
    fechamento que vai entrar no IFR no minuto seguinte é o último
    negociado — não o primeiro.
    """
    ag = AgregadorIFR(periodo=3)
    _sobe(ag, 0, [100, 101])
    _sobe(ag, 1, [102, 103])
    _sobe(ag, 2, [104, 105])
    _sobe(ag, 3, [106, 107])
    _sobe(ag, 4, [108, 109])
    _sobe(ag, 5, [110])            # o candle de 10:05 abre em 110
    antes = ag.ifr_atual()
    assert antes is not None and ag.n_fechados == 5
    assert ag.ifr_fechado() == antes
    ag.empurra(T0 + 5 * 60 + 30, 100.0)     # o minuto corrente desaba
    assert ag.candle_atual().fecha == 100.0, "OHLC não acompanhou o last"
    assert ag.ifr_atual() == antes, "IFR não pode reagir antes do fechamento"
    # o minuto seguinte fecha o candle em 100: AÍ o IFR cai
    ag.empurra(T0 + 6 * 60, 100.0)
    assert ag.ifr_fechado() is not None and ag.ifr_fechado() < antes


def test_ifr_atual_igual_ao_fechado_sem_candle_aberto():
    ag = AgregadorIFR(periodo=2)
    _sobe(ag, 0, [10, 11])
    _sobe(ag, 1, [12, 13])
    _sobe(ag, 2, [14])            # fecha dois candles -> há IFR
    ag.empurra(T0 + 2 * 60 + 10, 14.0)   # mesmo preço do fechamento anterior
    assert ag.ifr_fechado() == ag.ifr_atual()


# ──────────────────────────────────────────────────────────── last inválido
@pytest.mark.parametrize("preco", [0.0, -1.0, -150_000.0])
def test_last_nao_positivo_e_descartado(preco):
    ag = AgregadorIFR()
    assert ag.empurra(T0, 100.0) is True
    assert ag.empurra(T0 + 1, preco) is False
    c = ag.candle_atual()
    assert (c.maxima, c.minima, c.fecha) == (100.0, 100.0, 100.0), (
        f"last={preco} entrou no OHLC: {c}")


def test_primeiro_tick_sendo_zero_nao_abre_candle():
    ag = AgregadorIFR()
    assert ag.empurra(T0, 0.0) is False
    assert ag.candle_atual() is None


# ───────────────────────────────────────────────────────── tick retroativo
def test_tick_retroativo_nao_reescreve_candle_fechado():
    ag = AgregadorIFR()
    _sobe(ag, 0, [100, 101])
    _sobe(ag, 1, [102, 103])       # fecha o candle de 10:00 com fechamento 101
    _sobe(ag, 2, [104])            # abre o de 10:02
    assert ag.fechamentos() == [101.0, 103.0]

    # recuperação de buraco: chega um negócio de 10:01 DEPOIS do de 10:02
    entrou = ag.empurra(T0 + 1 * 60 + 20, 50.0)
    assert entrou is False, "tick de minuto já fechado tem de ser recusado"
    assert ag.fechamentos() == [101.0, 103.0], "o passado não muda"
    c = ag.candle_atual()
    assert (c.minima, c.fecha) == (104.0, 104.0), f"candle corrente corrompido: {c}"


def test_retrocesso_global_descarta_ate_tick_do_minuto_corrente():
    """Um `ts` menor que o último recebido não entra, mesmo no minuto atual.

    É a guarda mais dura que a primeira. Sem ela, o lote de recuperação —
    que varre um intervalo inteiro — entregaria ticks do mesmo minuto fora
    de ordem e o fechamento do candle viraria o do meio da rajada.
    """
    ag = AgregadorIFR()
    _sobe(ag, 0, [100, 105, 103])
    assert ag.candle_atual().fecha == 103.0
    assert ag.empurra(T0 + 1, 999.0) is False     # ts anterior ao último visto
    assert ag.candle_atual().fecha == 103.0


def test_candle_ja_fechado_nao_aceita_tick_de_minuto_anterior():
    """A guarda `minuto < corrente`, isolada do retrocesso global.

    Cenário real (recuperação de buraco): o poll fica vazio do minuto 10:01
    inteiro, então o candle de 10:01 nunca abriu e o corrente já é o de
    10:02. Depois a recuperação entrega os ticks de 10:01 com `ts` crescente
    e POR ISSO maiores que o último visto — `ts >= ultimo_ts` não segura.
    Sem a guarda do minuto, esses ticks entrariam no candle de 10:02 e o
    fechamento dele viraria o preço de 10:01.
    """
    ag = AgregadorIFR()
    ag.empurra(T0 + 0 * 60 + 10, 100.0)     # 10:00:10 abre o candle de 10:00
    ag.empurra(T0 + 2 * 60 + 5, 104.0)      # 10:02:05 — 10:01 nunca abriu
    abertura = ag.candle_atual().abre
    # A recuperação entrega 10:01:30 DEPOIS do de 10:02, com o relógio global
    # zerado (lote novo, recuperação copiou só o intervalo): o retrocesso não
    # pega, só a guarda de minuto.
    ag._ultimo_ts = 0.0
    assert ag.empurra(T0 + 1 * 60 + 30, 50.0) is False
    assert (ag.candle_atual().abre, ag.candle_atual().fecha) == (abertura, 104.0)


def test_minutos_que_nao_aparecem_nao_viram_candle():
    """Um minuto sem negócio não gera candle vazio nem IFR inventado."""
    ag = AgregadorIFR(periodo=2)
    _sobe(ag, 0, [100])
    _sobe(ag, 5, [110])          # 4 minutos de silêncio entre 10:00 e 10:05
    assert ag.n_fechados == 1, (
        "só o candle de 10:00 fechou; minutos sem tick não viram candle")
    assert ag.fechamentos() == [100.0]


# ────────────────────────────────────────────────────────────── o IFR em si
def test_wilder_bate_com_calculo_manual():
    """Referência à mão: `periodo=3`, série de fechamentos (10,12,11,14,13).

    Cada candle tem DOIS ticks no próprio minuto (primeiro abre, último
    fecha). Um tick só por minuto deixa o candle sem corpo, e aí o lado
    dele — que decide ganho ou perda — não é observável.

    Wilder: média simples dos 3 primeiros deltas, depois recursivo.
    Com 4 fechamentos (deltas +2, -1, +3):
        g = (2 + 0 + 3)/3 = 1.6667 ; p = (0 + 1 + 0)/3 = 0.3333
        RS = 5.0 -> IFR = 100 - 100/6 = 83.3333
    Com o 5º fechamento (delta 14 -> 13, baixa, força 2):
        g = 1.6667*2/3 = 1.1111 ; p = (0.3333*2 + 2)/3 = 0.5556
        RS = 2.0 -> IFR = 100 - 100/3 = 66.6667
    Se o agregador devolver 83,3333 aqui, o 5º delta não entrou; se
    devolver 55,5556, a perda foi contada como 2 em DOIS lugares (a conta
    que o autor deste teste errou primeiro). É esse par que o teste separa.
    """
    ag = AgregadorIFR(periodo=3)
    for minuto, (abre, fecha) in enumerate([(10, 10), (10, 12), (12, 11),
                                            (11, 14), (14, 13)]):
        ag.empurra(T0 + minuto * 60, abre)
        ag.empurra(T0 + minuto * 60 + 30, fecha)
    assert ag.fechamentos() == [10.0, 12.0, 11.0, 14.0], (
        "o candle do minuto 4 ainda está aberto")
    assert ag.ifr_fechado() == pytest.approx(83.3333333, abs=1e-6)
    ag.empurra(T0 + 5 * 60, 13.0)       # fecha o 5º candle
    assert ag.fechamentos() == [10.0, 12.0, 11.0, 14.0, 13.0]
    # Wilder acumulado: g = 1.1111 ; p = (0.3333*2 + 2)/3 = 0.5556
    #   -> RS = 2.0 -> IFR = 100 - 100/3 = 66.6667
    assert ag.ifr_fechado() == pytest.approx(66.6666667, abs=1e-6)


def test_so_alta_da_ifr_100_e_so_queda_da_ifr_0():
    # um tick por minuto só abre candle: o candle precisa de corpo
    # (dois ticks no mesmo minuto) para ter lado. Ver `_lado_do_candle`.
    sobe = AgregadorIFR(periodo=2)
    for i in range(5):
        sobe.empurra(T0 + i * 60, 100.0 + i)          # abre
        sobe.empurra(T0 + i * 60 + 30, 100.5 + i)     # fecha mais alto
    assert sobe.ifr_fechado() == 100.0

    cai = AgregadorIFR(periodo=2)
    for i in range(5):
        cai.empurra(T0 + i * 60, 100.0 - i)
        cai.empurra(T0 + i * 60 + 30, 99.5 - i)
    assert cai.ifr_fechado() == 0.0


def test_um_tick_por_minuto_nao_tem_corpo_e_nao_vira_ganho():
    """Candle aberto e fechado no mesmo tick: corpo zero, lado zero.

    Este é o modo do teste `test_so_alta_da_ifr_100` antigo, que usava um
    tick por minuto — e por isso todo candle saía doji. Não é desejável:
    um minuto com um único negócio não tem direção observável no corpo.
    """
    ag = AgregadorIFR(periodo=2)
    for i in range(5):
        ag.empurra(T0 + i * 60, 100.0 + i)
    assert ag.fechamentos() == [100.0, 101.0, 102.0, 103.0]
    assert ag._media_g == 0.0 and ag._media_p == 0.0


def test_aquecimento_devolve_none_e_nao_zero():
    ag = AgregadorIFR(periodo=14)
    for i in range(15):                # 14 fechamentos -> 13 deltas
        ag.empurra(T0 + i * 60, 100.0 + i)
    assert ag.ifr_atual() is None
    ag.empurra(T0 + 15 * 60, 120.0)    # 15º fechamento -> 14 deltas
    assert ag.ifr_fechado() is not None


def test_zera_dia_limpa_tudo():
    ag = AgregadorIFR(periodo=2)
    for i in range(6):
        ag.empurra(T0 + i * 60, 100.0 + i)
    assert ag.ifr_fechado() is not None
    ag.zera()
    assert ag.n_fechados == 0 and ag.ifr_fechado() is None
    assert ag.candle_atual() is None


def test_periodo_invalido_recusa_na_construcao():
    with pytest.raises(ValueError):
        AgregadorIFR(periodo=0)


# ───────────────────────────────────────────────────────────── o veto
@pytest.mark.parametrize("direcao,ifr,esperado", [
    (1, 71.0, True),      # compra em sobrecompra: barra
    (1, 70.0, False),     # IGUALDADE não barra (a regra é `>` estrito)
    (1, 69.9, False),
    (1, None, False),     # aquecimento não barra
    (-1, 29.0, True),     # venda em sobrevenda: barra
    (-1, 30.0, False),    # IGUALDADE não barra (`<` estrito)
    (-1, 30.1, False),
    (-1, None, False),
    (0, 99.0, False),     # direção 0 não é entrada
    (1, 0.0, False),      # IFR 0 (só queda) não impede compra
    (-1, 100.0, False),   # IFR 100 (só alta) não impede venda
])
def test_veto_de_compra_e_venda(direcao, ifr, esperado):
    assert bloqueia_por_ifr(direcao, ifr, sobrecompra=70.0, sobrevenda=30.0) is esperado


def test_limiares_sao_parametrizaveis():
    assert bloqueia_por_ifr(1, 74.0, 75.0, 25.0) is False
    assert bloqueia_por_ifr(1, 76.0, 75.0, 25.0) is True
    assert bloqueia_por_ifr(-1, 26.0, 75.0, 25.0) is False
    assert bloqueia_por_ifr(-1, 24.0, 75.0, 25.0) is True
