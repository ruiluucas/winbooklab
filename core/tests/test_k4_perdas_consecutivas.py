"""K4 — `perdas_consecutivas` tinha limite configurado e NENHUM alimentador.

O DEFEITO
    `LimitesRisco.perdas_consecutivas_max` existe, o guardião lê o valor em
    `RetratoRisco.perdas_consecutivas` e compara com o limite — mas o campo
    nunca era escrito. `SessaoA9.perdas_consecutivas` nascia 0 e ficava 0.

    Efeito: o limite de 3 perdas seguidas podia disparar só se alguém mexesse
    no atributo na mão. Na prática, desligado desde sempre.

DECISÕES DO DONO (04/12/2026) — cada uma vira um teste abaixo
    1. Fechamento REJEITADO pelo broker não conta.
    2. Empate exato conta como PERDA — "pq teve os custos".
    3. `resultado >= 0` zera a sequência; `resultado < 0` incrementa.
    4. Só operação ENCERRADA conta (a saída, não a entrada).

POR QUE DERIVAR DOS DEALS E NÃO CONTAR NO ENVIO
    Contar "enviei a ordem de saída" faz a sequência andar antes de o broker
    responder: um fechamento rejeitado viraria perda que não existiu. Os
    deals são o registro do que ACONTECEU — a decisão nº 1 só é respeitável
    lendo-os.
"""
from __future__ import annotations

import datetime as dt
import os
import sys

CORE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(CORE, "python"))

from winbookcore.dominio.realizado import perdas_consecutivas  # noqa: E402

SIMB = "WINZ26"
MAGIC = 7
AGORA = dt.datetime(2026, 12, 4, 15, 0, tzinfo=dt.timezone.utc).timestamp()


def _deal(t, profit, entry=1, symbol=SIMB, magic=MAGIC, **extra):
    d = {"time": t, "profit": profit, "entry": entry,
         "symbol": symbol, "magic": magic}
    d.update(extra)
    return d


def _contar(deals):
    return perdas_consecutivas(deals, SIMB, MAGIC, AGORA)


def test_k4_sem_deals_e_sequencia_zero():
    assert _contar([]) == 0
    assert _contar(None) == 0


def test_k4_perdas_seguidas_contam():
    """Três saídas negativas seguidas = 3."""
    deals = [
        _deal(AGORA - 3000, -100.0),
        _deal(AGORA - 2000, -50.0),
        _deal(AGORA - 1000, -80.0),
    ]
    assert _contar(deals) == 3


def test_k4_ganho_zera_a_sequencia():
    """Conta só o que veio DEPOIS do último ganho."""
    deals = [
        _deal(AGORA - 4000, -100.0),
        _deal(AGORA - 3000, -50.0),
        _deal(AGORA - 2000, +30.0),   # zera
        _deal(AGORA - 1000, -80.0),   # 1
    ]
    assert _contar(deals) == 1


def test_k4_empate_conta_como_perda():
    """Decisão do dono: "perda né, pq teve os custos".

    Um `profit` exatamente 0 é raro (custo de ~10,06 pts por trade), mas se
    aparecer não é ganho: o dinheiro não voltou.
    """
    deals = [
        _deal(AGORA - 3000, -100.0),
        _deal(AGORA - 2000, 0.0),     # empate -> perda
        _deal(AGORA - 1000, -80.0),
    ]
    assert _contar(deals) == 3, "empate exato deve INCREMENTAR"


def test_k4_a_entrada_nao_conta():
    """`entry=0` é abertura; só a SAÍDA realiza."""
    deals = [
        _deal(AGORA - 2000, -100.0, entry=0),   # entrada, ignora
        _deal(AGORA - 1000, -80.0, entry=1),    # saída
    ]
    assert _contar(deals) == 1


def test_k4_fechamento_parcial_conta_pelo_resultado_da_perna():
    """`entry=2` (INOUT) é saída: conta como qualquer outra."""
    deals = [_deal(AGORA - 1000, -25.0, entry=2)]
    assert _contar(deals) == 1


def test_k4_outro_symbol_ou_magic_nao_conta():
    deals = [
        _deal(AGORA - 1000, -100.0, symbol="WDOZ26"),
        _deal(AGORA - 900, -100.0, magic=999),
        _deal(AGORA - 800, +10.0),          # nosso e positivo
    ]
    assert _contar(deals) == 0, "operação de fora do escopo zerou a sequência"


def test_k4_deal_fora_da_janela_nao_conta():
    """Só o dia de hoje — a sequência não atravessa o fechamento do dia."""
    deals = [
        _deal(AGORA - 86400 * 2, -100.0),
        _deal(AGORA - 1000, -50.0),
    ]
    assert _contar(deals) == 1


def test_k4_ordem_cronologica_nao_depende_da_lista_chegar_ordenada():
    """O MT5 pode devolver fora de ordem; a sequência é pelo TEMPO."""
    deals = [
        _deal(AGORA - 1000, -80.0),    # mais NOVO: perda
        _deal(AGORA - 2000, +30.0),    # ganho antes dele
        _deal(AGORA - 3000, -100.0),
    ]
    assert _contar(deals) == 1


def test_k4_dado_corrompido_e_ignorado_sem_quebrar():
    deals = [
        _deal(AGORA - 3000, -100.0),
        {"time": None, "profit": -50.0, "entry": 1, "symbol": SIMB, "magic": MAGIC},
        _deal(AGORA - 1000, -80.0),
    ]
    assert _contar(deals) == 2


def test_k4_sem_deals_do_dia_nao_zera_o_que_ja_era_perda():
    """Lista vazia => 0 perdas NO DIA. É o número honesto: não há evidência."""
    assert _contar([]) == 0
