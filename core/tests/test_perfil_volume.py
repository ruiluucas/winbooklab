"""Volume Profile incremental: POC/VAH/VAL, Delta, D-1 e janela móvel.

O QUE ESTÁ FIXADO AQUI
    - POC é o bin de maior volume; VAH/VAL cobrem 70% expandindo do POC;
    - Delta ignora `lado == 0`, mas esse volume CONTA em `vol_total`;
    - a virada de dia arquiva o perfil em `perfil_d1` antes de zerar;
    - `poc_d1_virgem` cai no primeiro toque e não volta;
    - o Rolling subtrai em O(1) o que sai da janela;
    - bin de 15/25 pts agrupa.

CÁLCULO ESPERADO À MÃO (teste de VAH/VAL)
    5 bins, volumes: 100 no 170.000, 10 em 170.005, 5 em 169.995,
    2 em 170.010, 3 em 169.990. Total = 120. 70% = 84.
    Expandindo do POC (170.000, vol 100 >= 84) -> já cobre 70%.
    Logo VAH = VAL = POC = 170.000.
"""
from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.perfil_volume import (  # noqa: E402
    HVN_FATOR, LVN_FATOR, VAL_PCT, NivelVolume, RollingProfile,
    SessionProfile, arredonda_bin,
)

BIN = 5


def _sessao_com(volumes: dict[float, float], lado: int = 0) -> SessionProfile:
    s = SessionProfile(bin_pontos=BIN)
    for preco, vol in volumes.items():
        s.soma(preco, vol, lado)
    return s


# ------------------------------------------------------------- bin
def test_arredonda_bin_half_up():
    assert arredonda_bin(170_002.0, 5) == 170_000.0
    assert arredonda_bin(170_003.0, 5) == 170_005.0
    assert arredonda_bin(170_002.5, 5) == 170_005.0


def test_arredonda_bin_agrupa_em_15_e_25():
    assert arredonda_bin(170_007.0, 15) == 170_010.0
    assert arredonda_bin(170_012.0, 15) == 170_010.0
    assert arredonda_bin(170_013.0, 25) == 170_025.0


def test_bin_invalido_levanta():
    with pytest.raises(ValueError):
        arredonda_bin(170_000.0, 0)


# ------------------------------------------------------- POC/VAH/VAL
def test_poc_e_o_bin_de_maior_volume():
    s = _sessao_com({170_000.0: 10, 170_005.0: 50, 170_010.0: 30})
    assert s.resumo().poc == 170_005.0


def test_va_cobre_70_por_cento():
    """Volumes que exigem expansão dos dois lados."""
    # 170.000=40 (POC), 170.005=30, 169.995=20, 170.010=10, 169.990=5
    # total=105, 70%=73,5 -> POC já tem 40; precisa +33,5
    # acima=30 (170.005) -> 70; abaixo=20 (169.995) -> 90 >= 73,5
    s = _sessao_com({170_000.0: 40, 170_005.0: 30, 169_995.0: 20,
                     170_010.0: 10, 169_990.0: 5})
    r = s.resumo()
    assert r.poc == 170_000.0
    assert r.val == 169_995.0
    assert r.vah == 170_005.0


def test_va_simples_quando_poc_domina():
    s = _sessao_com({170_000.0: 100, 170_005.0: 10, 169_995.0: 5,
                     170_010.0: 2, 169_990.0: 3})
    r = s.resumo()
    assert r.poc == r.vah == r.val == 170_000.0


def test_val_pct_e_setenta_por_cento():
    assert VAL_PCT == pytest.approx(0.70)


def test_perfil_vazio_devolve_none():
    r = SessionProfile().resumo()
    assert r.poc is None and r.vah is None and r.val is None
    assert r.vazio() is True


# ------------------------------------------------------------- Delta
def test_delta_ignora_lado_zero_mas_conta_no_total():
    n = NivelVolume(preco=170_000.0)
    n.soma(10, lado=+1)
    n.soma(4, lado=-1)
    n.soma(100, lado=0)          # lado desconhecido
    assert n.vol_total == pytest.approx(114.0), "lado 0 soma no TOTAL"
    assert n.delta == pytest.approx(6.0), "lado 0 NÃO entra no Delta"
    assert n.vol_compra == pytest.approx(10.0)
    assert n.vol_venda == pytest.approx(4.0)


def test_delta_da_sessao_agrega_bins():
    s = SessionProfile(bin_pontos=BIN)
    s.soma(170_000.0, 10, +1)
    s.soma(170_005.0, 4, -1)
    s.soma(170_010.0, 99, 0)
    r = s.resumo()
    assert r.delta == pytest.approx(6.0)
    assert r.vol_total == pytest.approx(113.0)


def test_volume_zero_ou_negativo_e_ignorado():
    n = NivelVolume(preco=170_000.0)
    n.soma(0, +1)
    n.soma(-5, +1)
    assert n.vol_total == 0 and n.n_ticks == 0


# ----------------------------------------------------------- HVN/LVN
def test_hvn_e_lvn_pela_media_dos_bins_ocupados():
    # 3 bins: 100, 10, 1 -> total=111, media=37
    # HVN: >= 2*37=74 -> só 100
    # LVN: <= 0.4*37=14.8 -> 10 e 1
    s = _sessao_com({170_000.0: 100, 170_005.0: 10, 170_010.0: 1})
    r = s.resumo()
    assert r.hvn == [170_000.0]
    assert set(r.lvn) == {170_005.0, 170_010.0}


def test_fatores_hvn_lvn():
    assert HVN_FATOR == pytest.approx(2.0)
    assert LVN_FATOR == pytest.approx(0.4)


# -------------------------------------------------------- virada de dia
def test_zera_dia_arquiva_perfil_d1():
    s = SessionProfile(bin_pontos=BIN)
    s.soma(170_000.0, 40, +1)
    s.soma(170_005.0, 10, -1)
    d1 = s.zera_dia()

    assert d1 is not None and d1.poc == 170_000.0
    assert s.perfil_d1 is d1
    assert s.resumo().poc is None, "a sessão nova começa vazia"
    assert s.bins == {}
    assert s.vol_total == 0.0


def test_zera_dia_com_sessao_vazia_nao_apaga_d1():
    s = SessionProfile(bin_pontos=BIN)
    s.soma(170_000.0, 10, +1)
    s.zera_dia()
    anterior = s.perfil_d1
    s.zera_dia()                 # sessão vazia
    assert s.perfil_d1 is anterior, "D-1 não pode virar None por dia sem dado"


def test_poc_d1_virgem_cai_no_primeiro_toque_e_nao_volta():
    s = SessionProfile(bin_pontos=BIN)
    s.soma(170_000.0, 50, +1)
    s.zera_dia()
    assert s.poc_d1_virgem is False    # ainda não foi avaliado

    assert s.toca(171_000.0) is False  # longe
    assert s.poc_d1_virgem is False

    assert s.toca(170_000.0) is True   # tocou
    assert s.poc_d1_virgem is False

    assert s.toca(170_000.0) is False  # não registra de novo
    assert s.poc_d1_virgem is False


def test_poc_d1_virgem_verdadeiro_antes_de_tocar():
    s = SessionProfile(bin_pontos=BIN)
    s.soma(170_000.0, 50, +1)
    s.zera_dia()
    s.poc_d1_virgem = True             # estado que o detector mantém
    assert s.toca(171_000.0) is False
    assert s.poc_d1_virgem is True, "referência segue intocada"


# ---------------------------------------------------------- Rolling
def test_rolling_subtrai_o_que_sai_da_janela():
    r = RollingProfile(janela_s=10.0, bin_pontos=BIN)
    r.soma_em(100.0, 170_000.0, 10, +1)
    r.soma_em(105.0, 170_005.0, 20, +1)
    assert r.resumo().vol_total == pytest.approx(30.0)

    # em t=112, o de t=100 saiu (corte 102)
    r.soma_em(112.0, 170_010.0, 5, -1)
    assert r.resumo().vol_total == pytest.approx(25.0), "só o de 100 saiu"
    assert r.resumo().poc == 170_005.0


def test_rolling_esvazia_quando_tudo_expira():
    r = RollingProfile(janela_s=5.0, bin_pontos=BIN)
    r.soma_em(100.0, 170_000.0, 10, +1)
    r.soma_em(200.0, 170_000.0, 1, +1)
    assert r.resumo().vol_total == pytest.approx(1.0)
    assert r.resumo().poc == 170_000.0


def test_rolling_janela_padrao_e_30_min():
    assert RollingProfile().janela_s == pytest.approx(1800.0)


def test_rolling_delta_tambem_expira():
    r = RollingProfile(janela_s=10.0, bin_pontos=BIN)
    r.soma_em(100.0, 170_000.0, 30, +1)
    r.soma_em(105.0, 170_000.0, 5, -1)
    assert r.resumo().delta == pytest.approx(25.0)
    # em t=120 o corte é 110: a compra (t=100) E a venda (t=105) expiraram.
    r.soma_em(120.0, 170_000.0, 1, +1)
    assert r.resumo().delta == pytest.approx(1.0), "janela de 10 s em t=120 começa em 110"


def test_zera_limpa_tudo():
    s = SessionProfile(bin_pontos=BIN)
    s.soma(170_000.0, 10, +1)
    s.zera()
    assert s.bins == {} and s.vol_total == 0 and s.resumo().poc is None
