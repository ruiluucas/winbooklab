from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.mercado import Snapshot  # noqa: E402
from winbookcore.dominio.rastreador import RastreadorMicroestrutura  # noqa: E402

def _snap(ts: float, mid: float) -> Snapshot:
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
    t = _empurra_bloco(r, t, volume_por_tick=10.0)
    t = _empurra_bloco(r, t, volume_por_tick=10.0)
    base = r._agressao_janela_anterior
    assert base > 0, "a base deveria ter sido capturada ao expirar o bloco 1"
    t = _empurra_bloco(r, t, volume_por_tick=5.0)
    depois = r._agressao_janela_anterior

    razao = depois / base
    assert razao <= 0.6, (
        f"razão agora/antes = {razao:.3f} (base={base:.0f}, depois={depois:.0f}). "
        f"Com queda de 50% no volume a razão deveria cair para ~0,5; se está "
        f"em ~1,0 a janela deslizante está mascarando a queda e o gatilho de "
        f"exaustão nunca dispara em produção.")

def test_funcao_pura_dispara_com_base_de_outra_escala():
    from winbookcore.dominio.microestrutura import LeituraFluxo, exaustao

    leitura = LeituraFluxo(
        vol_compra=150.0, vol_venda=50.0,
        preco_ini=100000.0, preco_fim=100010.0,
        q_bid=100.0, q_bid_antes=100.0, q_ask=100.0, q_ask_antes=100.0,
        ofi_1s=-30.0,
    )
    assert exaustao(leitura, 5.0, agressao_antes=500.0) == "alta"
