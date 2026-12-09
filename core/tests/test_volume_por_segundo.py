"""Volume agressivo DISCRETO por segundo — o que o bookmap desenha.

BUG QUE ESTE ARQUIVO COBRE (23/11/2026)
    O core publicava `volAgressivo` como soma de uma JANELA MÓVEL de 30 s, e
    o app plotava esse acumulado em TODA coluna do bookmap.

    Resultado visual, relatado pelo usuário:
      - "rampa/cauda decrescente": conforme os segundos antigos expiravam da
        janela, o valor caía sozinho, sem o mercado mudar;
      - "vazio à direita": as colunas do presente ficavam zeradas enquanto a
        janela não enchia.

    O histograma contava uma história que não aconteceu.

O QUE ESTÁ FIXADO
    1. cada segundo tem seu próprio balde (compra, venda);
    2. lado 0 (leilão/cross) não entra em nenhum dos dois;
    3. a janela devolve só os segundos dentro de `VOL_SEGUNDOS`;
    4. segundo sem negócio NÃO aparece na lista — ausência de agressão não é
       o mesmo que ausência de dado;
    5. a soma é O(1) por tick (não varre a janela).
"""
from __future__ import annotations

import os
import sys
import time

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    VOL_SEGUNDOS, ColetarSnapshot, EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.mercado import Tick  # noqa: E402

T0 = 1_763_600_000


def _a9_base() -> dict:
    """Dict mínimo que `montar_estado` exige (o que o motor publicaria)."""
    return {"zonas": [], "pernadas": 0, "pernada_mediana": None, "alvo": None,
            "stop": None, "posicao": None, "trades": [], "stats": {},
            "sigma": None, "ativo": False, "modo": "paper"}


def _tick(ts: float, lado: int, vol: float) -> Tick:
    return Tick(ts=__import__("datetime").datetime.fromtimestamp(
        ts, __import__("datetime").timezone.utc),
        symbol="WINZ26", time_msc=int(ts * 1000),
        bid=170000.0, ask=170005.0, last=170000.0,
        volume=vol, lado=lado,
        t_recv_ns=0, t_ponte_ns=0, t_commit_ns=0, rtt_ponte_ns=0)


@pytest.fixture
def coletar():
    return ColetarSnapshot(EstadoDeMercado("WINZ26"), SessaoA9("WINZ26"))


def test_cada_segundo_tem_balde_proprio(coletar):
    """Não é acumulado: o segundo 1 não herda o valor do segundo 0."""
    coletar.aplicar_tick(_tick(T0 + 0.1, +1, 10))
    coletar.aplicar_tick(_tick(T0 + 0.5, +1, 5))
    coletar.aplicar_tick(_tick(T0 + 1.2, -1, 7))

    v = dict((s, (c, vd)) for s, c, vd in coletar.vol_agressivo_recente(T0 + 5))
    assert v[T0] == (15.0, 0.0), "segundo 0: 10+5 de compra"
    assert v[T0 + 1] == (0.0, 7.0), "segundo 1: só venda, NÃO 15 herdado"


def test_lado_zero_nao_conta_como_agressao(coletar):
    """Leilão/cross (lado=0) não é compra nem venda."""
    coletar.aplicar_tick(_tick(T0, +1, 10))
    coletar.aplicar_tick(_tick(T0, 0, 99))   # cross
    coletar.aplicar_tick(_tick(T0, -1, 4))

    v = dict((s, (c, vd)) for s, c, vd in coletar.vol_agressivo_recente(T0 + 5))
    assert v[T0] == (10.0, 4.0), f"lado 0 vazou: {v[T0]}"


def test_segundo_sem_negocio_nao_aparece(coletar):
    """Buraco de 1 s não vira (0,0) na lista — o app desenha ausência."""
    coletar.aplicar_tick(_tick(T0, +1, 3))
    coletar.aplicar_tick(_tick(T0 + 3, +1, 8))

    segs = [s for s, _, _ in coletar.vol_agressivo_recente(T0 + 5)]
    assert segs == [T0, T0 + 3], f"segundos apareceram: {segs}"
    assert T0 + 1 not in segs and T0 + 2 not in segs


def test_janela_descarta_segundos_antigos(coletar):
    """Só `VOL_SEGUNDOS` para trás entra no frame."""
    coletar.aplicar_tick(_tick(T0, +1, 5))
    agora = T0 + VOL_SEGUNDOS + 60
    coletar.aplicar_tick(_tick(agora, +1, 2))

    segs = [s for s, _, _ in coletar.vol_agressivo_recente(agora)]
    assert T0 not in segs, "segundo fora da janela ainda aparece"
    assert agora in segs


def test_lista_vem_ordenada_do_antigo_ao_novo(coletar):
    """A ordem importa: o app usa busca binária por segundo."""
    for d in (5, 1, 3, 0, 2):
        coletar.aplicar_tick(_tick(T0 + d, +1, 1))
    segs = [s for s, _, _ in coletar.vol_agressivo_recente(T0 + 10)]
    assert segs == sorted(segs), f"fora de ordem: {segs}"


def test_soma_e_o1_por_tick(coletar):
    """10 mil ticks não podem custar varredura — o balde é dict.

    Limite generoso (2 s) só para pegar regressão grosseira: se alguém trocar
    o dict por varredura de deque, isso explodiria.
    """
    t0 = time.perf_counter()
    for i in range(10_000):
        coletar.aplicar_tick(_tick(T0 + i * 0.001, +1, 1))
    dt = time.perf_counter() - t0
    assert dt < 2.0, f"10 mil ticks em {dt:.2f}s — soma deixou de ser O(1)"


def test_prune_nao_deixa_o_dict_crescer_sem_limite(coletar):
    """Depois de 2 dias de segundos, o dict fica limitado pela janela."""
    for s in range(0, 5_000):
        coletar.aplicar_tick(_tick(T0 + s, +1, 1))
    total = len(coletar.estado.vol_por_segundo)
    assert total <= VOL_SEGUNDOS * 2 + 10, f"dict cresceu para {total} segundos"


def test_vol_por_segundo_vai_no_frame(coletar):
    """O contrato publicado tem a chave, no formato (s, compra, venda)."""
    from winbookcore.aplicacao.publicar_estado import montar_estado

    coletar.aplicar_tick(_tick(T0, +1, 10))
    coletar.aplicar_tick(_tick(T0, -1, 4))
    d = montar_estado(
        None, _a9_base(), (0, 0), {}, {},
        vol_por_segundo=coletar.vol_agressivo_recente(T0 + 5))

    assert "volPorSegundo" in d, "chave ausente no frame"
    # DÉCIMOS INTEIROS (09/12/2026). Antes era `[[T0, 10.0, 4.0]]` (float).
    # Medido com valores reais do projeto: float 7.321 B vs int×10 6.718 B
    # (8,2% desta lista, ~5,7% do frame). O app divide por 10 ao ler
    # (`contrato.ts:volPorSegundo`).
    #
    # O teste trava o formato que ATRAVESSA o socket — não a conta interna:
    # se o Python voltar a mandar float, o app desenha 10× o volume.
    assert d["volPorSegundo"] == [[T0, 100, 40]]


def test_frame_sem_dado_traz_lista_vazia_nao_campo_ausente():
    """Contrato estável: a chave existe mesmo sem volume."""
    from winbookcore.aplicacao.publicar_estado import montar_estado

    d = montar_estado(None, _a9_base(), (0, 0), {}, {})
    assert d["volPorSegundo"] == []
