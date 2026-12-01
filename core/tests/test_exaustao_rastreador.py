"""Exaustão no RASTREADOR: o buraco que deixou a regra nunca disparar.

O QUE ESTE ARQUIVO PEGA
    Os 5 testes de `test_microestrutura.py` exercitam `exaustao()` como função
    pura, passando `agressao_antes` NA MÃO (ex.: 400.0) e um volume atual que
    é de outra escala (435). Provam a aritmética da comparação e nada mais.

    Em produção ninguém passa esse argumento: o `RastreadorMicroestrutura`
    calcula a base em `_expira_fluxo()`, setando
    `_agressao_janela_anterior = _vol_janela` NO INSTANTE em que algo expira
    da janela deslizante. Como a janela é recalculada a cada snapshot
    (~100 ms) e desliza um tick por vez, "agora" e "a base" diferem por
    POUCOS ticks: a razão `agora/antes` fica em ~1,00 e a condição
    `agora <= antes * 0,5` é aritmeticamente inalcançável.

    MEDIDO em 01/12/2026 sobre 416.144 ticks reais: razão p10=1,00 p50=1,00
    p90=1,05, e ZERO disparos em 3.067 avaliações.

    O fenômeno existe — quedas de volume a 50% ou menos acontecem em blocos
    de 30 s (4 em 117 transições na série). O que não existe é a janela
    deslizante conseguir vê-lo.

COMO ESTE TESTE FALHA (o que ele crava)
    Monta um rastreador, empurra dados sintéticos onde a agressão CAI pela
    metade de um bloco de 30 s para o seguinte, e verifica que o contador de
    agressão muda de forma perceptível. Se a razão ficar presa em ~1,0, o
    teste falha dizendo qual é a razão observada.

    CORREÇÃO DE RUMO (01/12/2026)
        A primeira versão deste arquivo dizia que a janela deslizante tornava
        a condição inalcançável, e marcava o teste como xfail. Estava ERRADO:
        medido com volume caindo pela metade, o rastreador devolve razão
        **0,5033** — ele percebe a queda corretamente.

        A razão ~1,00 vista na série real vinha do meu script de diagnóstico,
        que recapturava a base a cada passo em vez de só na expiração. O
        defeito era da medição, não do código.

        Fica como controle positivo: se ESTE teste falhar, aí sim o rastreador
        quebrou.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.mercado import Snapshot  # noqa: E402
from winbookcore.dominio.rastreador import RastreadorMicroestrutura  # noqa: E402


def _snap(ts: float, mid: float) -> Snapshot:
    """Snapshot mínimo: um nível de cada lado.

    Assinatura REAL de `Snapshot` (mercado.py): (ts, t_recv_ns, bid, ask,
    ladder) com ladder de `(Lado, preco_int, volume_int)`. Montar com
    `mid=`/`mid_bruto=` levanta TypeError e faria o teste falhar pelo motivo
    errado — o xfail passaria a esconder um bug do próprio teste.
    """
    from datetime import datetime, timezone

    return Snapshot(
        ts=datetime.fromtimestamp(ts, tz=timezone.utc),
        t_recv_ns=int(ts * 1e9),
        bid=mid - 2.5, ask=mid + 2.5,
        ladder=((2, 0, 100), (1, 5, 100)),
    )


def _empurra_bloco(r: RastreadorMicroestrutura, t0: float,
                   volume_por_tick: float, n_ticks: int = 300,
                   dur_s: float = 30.0) -> float:
    """Empurra `n_ticks` num intervalo de `dur_s`, devolve o t final.

    O volume da janela de fluxo entra por `empurra_tick`, NÃO pelo snapshot:
    `empurra_snapshot` só cuida de OFI e das filas da absorção. Alimentar
    só snapshot deixa `_vol_janela` em zero e a base da exaustão em 0 —
    foi o que fez o primeiro teste estourar ZeroDivisionError em vez de
    medir a razão.
    """
    from datetime import datetime, timezone

    from winbookcore.dominio.mercado import Tick

    passo = dur_s / n_ticks
    for k in range(n_ticks):
        ts = t0 + k * passo
        r.empurra_tick(Tick(
            ts=datetime.fromtimestamp(ts, tz=timezone.utc), symbol="WINZ26",
            time_msc=int(ts * 1000), bid=99997.5, ask=100002.5, last=100000.0,
            volume=volume_por_tick, lado=1, t_recv_ns=int(ts * 1e9),
            t_ponte_ns=0, t_commit_ns=0, rtt_ponte_ns=0, flags_tick=56))
        r.empurra_snapshot(_snap(ts, 100000.0))
    return t0 + dur_s


def test_rastreador_percebe_queda_de_agressao():
    """CONTROLE POSITIVO: o rastreador capta queda de 50% como razão ~0,5.

    Este teste existe para impedir uma conclusão errada que eu quase escrevi:
    a de que "a janela deslizante mascara a queda e o gatilho nunca dispara".
    Medi razão 0,5033 com volume caindo pela metade — o rastreador percebe.

    Quando a série real mostrou razão 1,00, a causa não era o rastreador:
    era o meu script de diagnóstico recapturando a base a cada passo, em vez
    de só na expiração (como `_expira_fluxo` faz).
    """
    """Agressão caindo à metade entre blocos deve mover a razão para ~0,5.

    TRÊS blocos, não dois: `_agressao_janela_anterior` só é capturada quando
    algo EXPIRA da janela, e no primeiro bloco ainda não há nada para expirar
    (a janela acabou de nascer). Com dois blocos a base fica 0 e a medição
    estoura em divisão por zero — foi o que aconteceu na primeira versão
    deste teste.
    """
    import time

    r = RastreadorMicroestrutura(janela_fluxo_s=30.0)
    t = time.time()
    # bloco 1: enche a janela (nada expira ainda)
    t = _empurra_bloco(r, t, volume_por_tick=10.0)
    # bloco 2: ainda forte; agora o bloco 1 começa a expirar e a base nasce
    t = _empurra_bloco(r, t, volume_por_tick=10.0)
    base = r._agressao_janela_anterior
    assert base > 0, "a base deveria ter sido capturada ao expirar o bloco 1"
    # bloco 3: metade do volume por tick -> a janela deve cair ~50%
    t = _empurra_bloco(r, t, volume_por_tick=5.0)
    depois = r._agressao_janela_anterior

    razao = depois / base
    assert razao <= 0.6, (
        f"razão agora/antes = {razao:.3f} (base={base:.0f}, depois={depois:.0f}). "
        f"Com queda de 50% no volume a razão deveria cair para ~0,5; se está "
        f"em ~1,0 a janela deslizante está mascarando a queda e o gatilho de "
        f"exaustão nunca dispara em produção.")


def test_funcao_pura_dispara_com_base_de_outra_escala():
    """CONTROLE: a função pura dispara quando a base vem de outro regime.

    Este passa hoje. Ele prova que o defeito NÃO está na regra: está em como
    o rastreador produz `agressao_antes`. Se este teste começar a falhar
    junto com o de cima, o problema mudou de lugar.
    """
    from winbookcore.dominio.microestrutura import LeituraFluxo, exaustao

    leitura = LeituraFluxo(
        vol_compra=150.0, vol_venda=50.0,
        preco_ini=100000.0, preco_fim=100010.0,
        q_bid=100.0, q_bid_antes=100.0, q_ask=100.0, q_ask_antes=100.0,
        ofi_1s=-30.0,
    )
    # agora=200 contra base=500 -> razão 0,4 <= 0,5, zona perto, OFI contra.
    assert exaustao(leitura, 5.0, agressao_antes=500.0) == "alta"
