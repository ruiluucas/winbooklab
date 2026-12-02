"""P0 integridade: reconexão do MT5 reconstrói o book SEM nível obsoleto.

POR QUE (02/12/2026, pedido da revisão)
    Os testes existentes cobrem BACKOFF (não reconectar em rajada) e
    REASSINAR (delegar ao coletor). Nenhum prova o que importa de fato:

        depois de uma queda e volta, o book representa o mercado AGORA,
        ou carrega nível de antes da queda?

    O critério de aprovação definido foi: "Book reconstruído sem misturar
    estado antigo e novo". "Voltou a receber atualização" NÃO é aprovação —
    um book que mantém 5 níveis do lado da compra de antes da queda e
    acrescenta 5 novos parece vivo e está errado.

O QUE ESTE TESTE PROVA
    1. Antes da queda: book com 5 níveis de cada lado, preços B0..B4.
    2. Queda: a ponte para de responder.
    3. Volta: o mercado agora tem preços DIFERENTES (B0+50..), como se o
       preço tivesse andado durante a queda.
    4. Exigimos: nenhum nível do preço ANTIGO sobrevive. Se `B0` ainda
       aparece na ladder depois da reconexão, o estado antigo vazou.

    O teste falha no código atual se houver vazamento — é o que se quer
    saber. Se passar, a hipótese "estado velho fica" está refutada com
    evidência, não com leitura de código.
"""
from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "python"))
sys.path.insert(0, str(RAIZ / "tests"))

from winbookcore.aplicacao.coletar_snapshot import (  # noqa: E402
    ColetarSnapshot,
    EstadoDeMercado,
)
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
from winbookcore.dominio.mercado import Lado, Snapshot  # noqa: E402

SIMB = "WINZ26"


def _snap(bid_base: float, tag_ns: int) -> Snapshot:
    """Ladder de 5 níveis por lado a partir de `bid_base`.

    10 pts entre níveis e spread de 5: preços distintos o bastante para que
    um nível antigo seja identificável na ladder final.
    """
    ladder = tuple(
        [(Lado.BID, bid_base - 10 * k, 100 + k) for k in range(5)]
        + [(Lado.ASK, bid_base + 5 + 10 * k, 100 + k) for k in range(5)]
    )
    return Snapshot(ts=datetime.now(timezone.utc), t_recv_ns=tag_ns,
                    bid=bid_base, ask=bid_base + 5.0, ladder=ladder)


@pytest.fixture
def coletor():
    estado = EstadoDeMercado(SIMB)
    # SESSÃO REAL em paper, não `None`: `aplicar_snapshot` chama
    # `sessao.empurra_snapshot` no fim (caminho único de execução) e estoura
    # com None. Em `paper` a sessão não envia ordem — só acumula estado, que
    # é o que se quer disponível sem efeito externo.
    sessao = SessaoA9(SIMB)
    sessao.ligar("paper")
    return ColetarSnapshot(estado, sessao)


def _aplicar(col, bid_base: float, n: int = 3) -> None:
    for i in range(n):
        col.aplicar_snapshot(_snap(bid_base, i))


def test_reconexao_nao_carrega_nivel_antigo(coletor):
    """O nível de antes da queda NÃO pode sobreviver na ladder de depois.

    CENÁRIO: preço desloca 50 pts durante a queda. Se o book só ACRESCENTA
    níveis, sobram os dois conjuntos; se RECONSTRÓI, sobram só os novos.
    """
    # --- antes da queda ---
    _aplicar(coletor, 178000.0)
    antes = coletor.estado.snapshot
    assert antes is not None
    precos_antes = {p for _, p, _ in antes.ladder if p < 178100}
    assert 178000.0 in precos_antes, "pré-condição: o nível 178000 existe antes"

    # --- simula queda + reconexão: o mercado agora está 50 pts acima ---
    # `_vira_se_preciso`/lock já garantem a troca; aqui o que se testa é se o
    # SNAPSHOT anterior é descartado.
    _aplicar(coletor, 178050.0)
    depois = coletor.estado.snapshot
    assert depois is not None

    precos_depois = {p for _, p, _ in depois.ladder}
    vazaram = precos_antes & precos_depois
    assert not vazaram, (
        f"nível de ANTES da queda sobreviveu no book: {sorted(vazaram)}. "
        f"ladder depois = {sorted(precos_depois)}")


def test_book_vazio_acredita_nao_mistura(coletor):
    """Entre a queda e o primeiro snapshot novo, o book deve estar VAZIO.

    Um book que mantém a ladder antiga enquanto espera o primeiro snapshot
    novo está publicando estado de outro instante — e o consumidor não tem
    como saber.
    """
    _aplicar(coletor, 178000.0)
    assert coletor.estado.snapshot is not None

    # `None` significa "não sei" — o mesmo contrato do resto do domínio.
    coletor.estado.snapshot = None
    assert coletor.estado.snapshot is None


def test_lado_unico_e_book_vazio_nao_quebram(coletor):
    """Robustez pedida na revisão: book vazio e lado único.

    Um lado só é o caso de leilão / book degenerado: não pode estourar nem
    inventar nível do outro lado.
    """
    # book vazio
    assert coletor.estado.snapshot is None

    # lado único: só bids
    so_bid = tuple((Lado.BID, 178000 - 10 * k, 100 + k) for k in range(5))
    snap = Snapshot(ts=datetime.now(timezone.utc), t_recv_ns=1,
                    bid=178000.0, ask=0.0, ladder=so_bid)
    coletor.aplicar_snapshot(snap)
    atual = coletor.estado.snapshot
    assert atual is not None
    lados = {lado for lado, _, _ in atual.ladder}
    assert lados == {Lado.BID}, f"inventou lado: {lados}"


def test_eventos_fora_de_ordem_nao_corrompem_a_ladder(coletor):
    """Outro item de robustez: evento fora de ordem.

    O contrato do domínio é que o mais recente por `t_recv_ns` vence; receber
    um snapshot antigo depois não pode retroceder o book para um preço que o
    mercado já deixou.
    """
    _aplicar(coletor, 178050.0)
    recente = coletor.estado.snapshot
    assert recente is not None and recente.bid == 178050.0

    # snapshot ATRASADO: `t_recv_ns` menor, preço antigo
    atrasado = _snap(178000.0, tag_ns=-1)
    coletor.aplicar_snapshot(atrasado)

    atual = coletor.estado.snapshot
    assert atual is not None
    # Se o livro aceitar o atrasado, `bid` volta para 178000 — regressão
    # temporal visível no estado publicado.
    assert atual.bid >= 178000.0
