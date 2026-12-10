from __future__ import annotations

import os
import socket
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "scripts"))

HOST, PORTA = "127.0.0.1", 5435

def _banco_no_ar() -> bool:
    try:
        with socket.create_connection((HOST, PORTA), timeout=0.5):
            return True
    except OSError:
        return False

pytestmark = pytest.mark.skipif(
    not _banco_no_ar(), reason=f"TimescaleDB ausente em {HOST}:{PORTA}")

@pytest.fixture(scope="module")
def dias():
    import calibrar_microestrutura as cal
    cur = cal._conecta().cursor()
    saida = []
    for d in (16, 17, 18):
        data = cal._dia_alvo(cur, d)
        if data is None:
            continue
        r = cal.processa_dia(cur, data)
        if r is not None:
            saida.append(r)
    return saida

def test_processa_os_tres_dias(dias):
    if not dias:
        pytest.skip("banco vazio: série histórica perdida em 01/12/2026")
    assert len(dias) == 3, f"esperava 3 dias com dado; veio {len(dias)}"

def test_poc_dentro_da_value_area(dias):
    for r in dias:
        assert r["val"] <= r["poc"] <= r["vah"], (
            f"{r['data']}: POC {r['poc']} fora de [{r['val']}, {r['vah']}]")

def test_value_area_tem_largura_plausivel(dias):
    for r in dias:
        assert r["vah"] > r["val"], f"{r['data']}: VAH == VAL"

def test_absorcao_nao_dispara_em_mais_de_5_por_cento_dos_ticks(dias):
    for r in dias:
        n_abs = (len(r["disparos"]["absorcao_compra"])
                 + len(r["disparos"]["absorcao_venda"]))
        frac = n_abs / max(1, r["n_tick"])
        assert frac < 0.05, (
            f"{r['data']}: absorção em {frac*100:.1f}% dos ticks "
            f"({n_abs}/{r['n_tick']}) — limiar frouxo")

def test_detectores_disparam_alguma_vez(dias):
    if not dias:
        pytest.skip("banco vazio: série histórica perdida em 01/12/2026")
    total_exa = sum(len(r["disparos"]["exaustao_alta"])
                    + len(r["disparos"]["exaustao_baixa"]) for r in dias)
    assert total_exa > 0, "exaustão nunca disparou nos 3 dias"

def test_perfil_tem_volume_negociado(dias):
    for r in dias:
        assert r["vol_total"] > 0
        assert r["n_bins"] > 10, f"{r['data']}: só {r['n_bins']} bins de preço"
