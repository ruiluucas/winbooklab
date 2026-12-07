"""Cursor da fita: rajada no mesmo milissegundo sem perda e sem duplicata.

O QUE ESTES TESTES PROVAM
    1. rajada de 5 negócios no MESMO `time_msc` — inclusive 2 com preço e
       lote idênticos — é capturada 100%;
    2. o poll seguinte devolve o mesmo lote (o MT5 faz isso) e NADA é
       duplicado;
    3. se a rajada cresce entre dois polls, só os novos entram;
    4. negócio antigo que reaparece na janela é descartado;
    5. a virada de dia não arrasta estado.

O DEFEITO QUE ISSO SUBSTITUI
    `adaptadores/coletor.py` fazia `if t.time_msc != ant: continue`. Dois
    negócios no mesmo ms → o segundo era descartado. Numa varredura de book
    isso apaga justamente a agressão que interessa.

CORRIGIDO 07/12/2026 — `agora_ns` OBRIGATÓRIO NA PRÁTICA
    A desambiguação por contagem sozinha perdia lote represado: o último ms
    de cada poll (o que ainda vai receber atrasados) era tratado como já
    contado. Os testes passavam SEM `agora_ns` porque, sem tempo, todo lote é
    "o primeiro" e nada é deduplicado — o teste não exercitava a fronteira.
    Agora `_poll(cur, lote, k)` passa o instante do poll como a produção faz
    (`ThreadTick._run_janela`: `novos(lote, agora_ns=t0)`).
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.cursor_fita import (  # noqa: E402
    I_FLAGS, I_LAST, I_MS, I_TIME, I_VOL_REAL, CursorFita,
)

T0 = 1_763_600_000          # segundo epoch qualquer (2025-11-19)

#: Base do relógio MONOTÔNICO usado nos testes (07/12/2026).
#:
#: O cursor desambigua entrega x re-entrega pelo TEMPO (ver
#: `MARGEM_FECHAMENTO_MS` e `_fechado`): quem chama `novos()` informa
#: `agora_ns`, o instante do poll. Os testes passavam sem — e sem tempo todo
#: lote era tratado como o PRIMEIRO, então a re-entrega contava em dobro.
#: Aqui o segundo `T0` do `time_msc` corresponde a este ns; um poll a cada
#: 50 ms é `P0 + i * PASSO_POLL`.
P0 = 10_000_000_000
PASSO_POLL = 50_000_000     # 50 ms entre polls (INTERVALO_TICK_S)


def _t(msc: int, last: float = 170_000.0, vol: float = 1.0,
       flags: int = 32, time_s: int = T0) -> tuple:
    """Tupla no formato da ponte: (time,bid,ask,last,volume,time_msc,flags,volume_real)."""
    return (time_s, last - 5.0, last, last, vol, msc, flags, vol)


def _poll(cur: CursorFita, lote, k: int = 0):
    """Um poll com o instante medido — como `ThreadTick` faz em produção.

    O `time_msc` do teste é relativo a `T0`, então o instante do poll tem de
    andar junto: `P0 + k*50ms + 120ms` de margem para o ms estar "fechado".
    """
    return cur.novos(lote, agora_ns=P0 + k * PASSO_POLL)


def test_rajada_de_5_no_mesmo_ms_captura_todos():
    """5 negócios no mesmo ms, 2 deles idênticos: entram os 5."""
    cur = CursorFita()
    lote = [
        _t(1000, 170_000, 10),
        _t(1000, 170_005, 5),
        _t(1000, 170_005, 5),      # idêntico ao anterior — negócio DIFERENTE
        _t(1000, 170_010, 3),
        _t(1000, 169_995, 7),
    ]
    novos = _poll(cur, lote)
    assert len(novos) == 5, f"rajada inteira tem de passar; veio {len(novos)}"
    assert cur.ultimo_msc == 1000
    assert cur.total == 5


def test_mesmo_lote_no_poll_seguinte_nao_duplica():
    """O MT5 devolve o mesmo lote de novo; nada pode ser recapturado."""
    cur = CursorFita()
    lote = [
        _t(1000, 170_000, 10),
        _t(1000, 170_005, 5),
        _t(1000, 170_005, 5),
        _t(1000, 170_010, 3),
        _t(1000, 169_995, 7),
    ]
    assert len(_poll(cur, lote, 0)) == 5
    repetido = _poll(cur, lote, 1)
    assert repetido == [], f"nada novo no lote repetido; veio {len(repetido)}"
    assert cur.total == 5


def test_rajada_que_cresce_entre_polls_pega_so_os_novos():
    """3 no primeiro poll, 5 no segundo (mesmo ms): entram só os 2 novos."""
    cur = CursorFita()
    iniciais = [_t(1000, 170_000, 10), _t(1000, 170_005, 5), _t(1000, 170_010, 3)]
    assert len(_poll(cur, iniciais, 0)) == 3

    crescido = iniciais + [_t(1000, 170_015, 8), _t(1000, 169_990, 4)]
    novos = _poll(cur, crescido, 1)
    assert len(novos) == 2, f"deviam entrar 2 novos; veio {len(novos)}"
    assert [t[I_LAST] for t in novos] == [170_015, 169_990]
    assert cur.total == 5


def test_ultimo_ms_ABERTO_recebe_atrasado_do_poll_seguinte():
    """O último ms entregue ganha negócio no poll seguinte — ele entra.

    FOI O DEFEITO DE 07/12: todo ms final de poll era tratado como "já
    contado". Uma rajada que o feed completa em duas entregas (~1 negócio a
    cada segundo de rajada limpa) perdia o que chegava na segunda — a
    diferença de -2 a -173 por minuto da auditoria.
    """
    cur = CursorFita()
    assert len(_poll(cur, [_t(1000, 170_000), _t(1001, 170_005)], 0)) == 2
    novos = _poll(cur, [_t(1000, 170_000), _t(1001, 170_005),
                        _t(1001, 170_010)], 1)
    assert [(n[I_MS], n[I_LAST]) for n in novos] == [(1001, 170_010)], (
        "o negócio novo no ms anterior NÃO entrou: o lote represado do feed "
        "é perdido")


def test_reentrega_identica_nao_duplica_mesmo_com_o_ms_ainda_aberto():
    """Re-entrega logo em seguida (mesmo ms ainda aberto) conta por CONTAGEM.

    Diferença para o teste do lote grande: aqui o segundo lote é IDÊNTICO.
    Sem contagem no ms aberto, cada re-poll nos 120 ms duplicava tudo — foi o
    que fez o dublê de integração travar (`n_tick` 0 por laço de dedupe).
    """
    cur = CursorFita()
    lote = [_t(1000, 170_000, 10), _t(1000, 170_005, 5)]
    assert len(_poll(cur, lote, 0)) == 2
    assert _poll(cur, lote, 1) == []
    assert _poll(cur, lote, 2) == []


def test_negocio_de_ms_antigo_e_descartado():
    """Lote com ms anterior ao último consumido não volta."""
    cur = CursorFita()
    _poll(cur, [_t(2000, 170_000, 1)], 0)
    assert cur.ultimo_msc == 2000

    novos = _poll(cur, [_t(1000, 170_000, 1), _t(2001, 170_005, 2)], 1)
    assert len(novos) == 1
    assert novos[0][I_MS] == 2001


def test_ms_novo_aceita_tudo_mesmo_com_assinatura_repetida():
    """Mesma assinatura em OUTRO ms é negócio novo, não repetição."""
    cur = CursorFita()
    _poll(cur, [_t(1000, 170_000, 5)], 0)
    novos = _poll(cur, [_t(1001, 170_000, 5)], 1)
    assert len(novos) == 1, "mesmo preço/lote em ms diferente é outro negócio"


def test_once_entrega_varios_ms_a_menos_de_200ms_nao_duplica():
    """Um segundo INTEIRO de rajada (vários ms) reentregue: só os novos do FIM.

    CENÁRIO REAL (07/12): poll pega [1000, 1001, 1002]; o poll seguinte traz
    o segundo inteiro de novo, com [1003] no fim. O dedupe por ms tem de
    segurar 1000-1002 e deixar passar 1003.
    """
    cur = CursorFita()
    p1 = [_t(1000), _t(1001), _t(1002)]
    assert len(_poll(cur, p1, 0)) == 3
    p2 = p1 + [_t(1003)]
    novos = _poll(cur, p2, 1)
    assert [n[I_MS] for n in novos] == [1003], (
        f"re-entrega duplicou/vazou: {[n[I_MS] for n in novos]}")


def test_dois_identicos_reentregues_com_terceiro_igual_entram_os_tres():
    """Três negócios IDENTICOS no mesmo ms entram os três — contagem, não set."""
    cur = CursorFita()
    lote = [_t(1000, 170_000, 7)] * 3
    novos = _poll(cur, lote, 0)
    assert len(novos) == 3, f"contagem colapsou idênticos: {len(novos)}"
    assert _poll(cur, lote, 1) == []


def test_sem_agora_ns_o_lote_inteiro_entra_na_primeira_leitura():
    """Sem instante medido, a primeira leitura aceita tudo.

    Compatibilidade deliberada: sem relógio do chamador não há como provar
    re-entrega, e a escolha é aceitar o lote inteiro. A partir daí a contagem
    por assinatura (que sempre existiu) continua barrando o re-poll idêntico —
    é o comportamento anterior a 07/12, preservado para chamador antigo.
    """
    cur = CursorFita()
    lote = [_t(1000), _t(1001)]
    assert len(cur.novos(lote)) == 2
    assert cur.novos(lote) == [], "re-poll idêntico continua deduplicado"


def test_desde_pede_janela_curta_terminando_agora():
    """A busca é uma janela curta que termina no relógio do SERVIDOR.

    HISTÓRICO (23/11/2026 — coleta travava em ~500 negócios)
        Tentativa 1: `T0 - 1` ("1 s de folga"). Com poll de 50 ms o último
        negócio tem menos de 1 s, então a janela nunca avançava.

        Tentativa 2: `T0` (segundo do último aceito). Pior: com
        `COUNT_TICKS=500`, o MT5 devolve os 500 negócios MAIS ANTIGOS a partir
        daquele segundo. Num pico há mais de 500 no mesmo segundo — os novos
        ficam no fim da lista, `novos()` descarta tudo, o cursor não avança.
        Medido: 500 ticks e congelamento, sem erro.

        Agora: janela de `JANELA_PEDIDO_S` terminando em `agora_s` (o relógio
        do servidor, atualizado a cada poll). Nunca satura e sempre inclui o
        negócio mais recente.
    """
    from winbookcore.dominio.cursor_fita import JANELA_PEDIDO_S

    cur = CursorFita(fallback_s=T0)
    assert cur.desde() == T0 - JANELA_PEDIDO_S, "sem leitura: janela no fallback"

    _poll(cur, [_t(1000, time_s=T0)], 0)
    cur.agora_s = T0 + 10
    assert cur.desde() == T0 + 10 - JANELA_PEDIDO_S
    # o segundo do último negócio NÃO manda mais: manda o relógio
    assert cur.desde() > cur.ultimo_time_s - JANELA_PEDIDO_S


def test_cobertura_usa_o_SEGUNDO_DO_DADO_nao_o_relogio():
    """`coberto_ate_s` tem piso no último negócio (07/12/2026).

    MEDIDO: a cobertura avançava até o relógio do servidor mesmo quando o
    lote não alcançava; na reconexão logo após o último tick, `planejar()`
    via buraco ZERO e 62 s ficavam de fora (LACUNA declarada, 0 recuperado).
    """
    cur = CursorFita()
    cur.agora_s = T0 + 100
    _poll(cur, [_t(T0 * 1000 + 2000)], 0)      # último dado: T0+2
    cur.atualizar_cobertura()
    assert cur.coberto_ate_s() == T0 + 100, (
        "lote não vazio: o relógio prova que não havia mais nada antes dele")
    assert cur.coberto_s == T0 + 2, (
        f"o piso tem de ser o DADO (T0+2), veio {cur.coberto_s - T0}")


def test_esquecer_zera_na_virada_de_dia():
    cur = CursorFita()
    _poll(cur, [_t(1000)], 0)
    cur.esquecer()
    assert cur.ultimo_msc == 0
    assert cur.desde() == 0
    # o mesmo negócio é aceito de novo: novo pregão, nova sessão
    assert len(_poll(cur, [_t(1000)], 1)) == 1


def test_lote_vazio_nao_mexe_no_cursor():
    cur = CursorFita()
    _poll(cur, [_t(1000)], 0)
    antes = cur.ultimo_msc
    assert _poll(cur, [], 1) == []
    assert cur.ultimo_msc == antes


def test_tick_sem_volume_tambem_passa():
    """Book de leilão pode vir com volume_real 0 — não é repetição."""
    cur = CursorFita()
    lote = [_t(1000, 170_000, 0, flags=8), _t(1000, 170_005, 0, flags=8)]
    assert len(_poll(cur, lote)) == 2
