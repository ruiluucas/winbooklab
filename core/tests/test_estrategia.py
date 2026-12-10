import json
import os
import sys

import pytest

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))

from winbookcore.dominio.a9 import (  # noqa: E402
    amplitude_percentual, decisao_entrada, pct, zigzag, zonas_de,
)
from winbookcore.dominio.parametros import (  # noqa: E402
    ALVO_PCT, CAMPO, CUSTO, FILTRO_ZIG, PERNADAS_MIN, STOP_PCT, TICK,
)

FIXTURE = json.load(open(os.path.join(AQUI, "fixtures", "mids_dia_20063.json")))
FIXTURE_DIA = json.load(open(os.path.join(AQUI, "fixtures", "mids_dia_completo.json")))

def test_pct_lista_vazia_e_none():
    assert pct([], 60) is None

def test_pct_unico_valor():
    assert pct([42], 60) == 42

def test_pct_interpola_como_o_js():
    assert pct([1, 2, 3, 4], 60) == pytest.approx(2.8)
    assert pct([1, 2, 3, 4], 30) == pytest.approx(1.9)
    assert pct([1, 2, 3, 4], 0) == 1
    assert pct([1, 2, 3, 4], 100) == 4

def test_pct_nao_muta_a_entrada():
    a = [5, 1, 3]
    pct(a, 50)
    assert a == [5, 1, 3]

def test_zigzag_curto_e_vazio():
    assert zigzag([]) == []
    assert zigzag([1]) == []
    assert zigzag([1, 50]) == []

def test_zigzag_serra_produz_pernadas() -> None:
    serra = [172_000]
    a = 172_000
    for i in range(6):
        p = 5 if i % 2 == 0 else -5
        for _ in range(20):
            a += p
            serra.append(a)
    amps = zigzag(serra, FILTRO_ZIG)
    assert amps, "serra de 100 pts tem que gerar pernada no zigzag corrigido"
    assert all(x == pytest.approx(100.0) for x in amps), (
        f"cada reversão da serra vale 100 pts; veio {sorted(set(amps))}"
    )

def test_zigzag_sobe_200_desce_200_gera_uma_pernada():
    mids = [172_000 + i * 5 for i in range(41)]
    mids += [172_200 - i * 5 for i in range(1, 41)]
    mids += [172_000 + i * 5 for i in range(1, 41)]
    amps = zigzag(mids, FILTRO_ZIG)
    assert len(amps) == 1, f"dois pivôs fechados = uma pernada; veio {len(amps)}"
    assert amps[0] == pytest.approx(200.0)

def test_zigzag_reproduz_o_book_real_do_dia():
    amps = zigzag(FIXTURE["mids"], FILTRO_ZIG)
    assert len(amps) > 2, "o zigzag corrigido acha mais pernadas que o defeituoso"
    assert all(a > 0 for a in amps)
    assert zigzag(FIXTURE["mids"], FILTRO_ZIG) == amps, "tem de ser determinístico"

def test_zigzag_amplitudes_sempre_positivas():
    amps = zigzag(FIXTURE["mids"], FILTRO_ZIG)
    assert all(a > 0 for a in amps)

def test_zigzag_limiar_maior_nao_gera_mais_pernadas():
    a50 = zigzag(FIXTURE["mids"], 50)
    a100 = zigzag(FIXTURE["mids"], 100)
    assert len(a100) <= len(a50)
    assert all(x >= 100 for x in a100)

def test_zigzag_e_deterministico():
    assert zigzag(FIXTURE["mids"], 50) == zigzag(FIXTURE["mids"], 50)

def test_zigzag_nao_muta_a_entrada():
    mids = list(FIXTURE["mids"])
    copia = list(mids)
    zigzag(mids, 50)
    assert mids == copia

def test_zonas_vazio():
    assert zonas_de([]) == []

def test_zonas_do_dado_real_tem_largura_minima():
    zonas = zonas_de(FIXTURE["mids"][-6000:])
    assert zonas
    for lo, hi in zonas:
        assert hi - lo >= TICK * 2
        assert lo % TICK == 0 and hi % TICK == 0

def test_zonas_preco_unico_e_descartado():
    assert zonas_de([172_300] * 200 + [172_400] * 2) == []

def test_zonas_aglutina_precos_contiguos():
    densos = [172_300] * 100 + [172_305] * 100 + [172_310] * 100
    ruido = [170_000 + i * 5 for i in range(100)]
    assert [172_300, 172_310] in zonas_de(densos + ruido)

def test_zonas_precos_fortes_distantes_nao_formam_zona():
    mids = ([172_300] * 100 + [172_305] * 100
            + [172_800] * 100 + [172_805] * 100
            + [170_000 + i * 5 for i in range(50)])
    assert zonas_de(mids) == []

def test_zonas_distribuicao_uniforme_nao_gera_zona():
    assert zonas_de([172_000 + i * 5 for i in range(200)]) == []

def test_zonas_focam_no_preco_denso():
    densos = [172_300] * 300 + [172_305] * 300 + [172_310] * 300
    ruido = [170_000 + i * 5 for i in range(300)]
    zonas = zonas_de(densos + ruido)
    assert any(lo <= 172_305 <= hi for lo, hi in zonas)

def test_constantes_do_a9_nao_mudaram():
    assert ALVO_PCT == 60
    assert STOP_PCT == 30
    assert abs(CUSTO - 10.06) < 1e-9, f"CUSTO = {CUSTO}, esperado 10,06"
    assert CAMPO == 10
    assert FILTRO_ZIG == 50

def test_decisao_entrada_borda_de_cima_com_compra():
    d, borda = decisao_entrada(172_305, 90, 40, [[172_300, 172_305]], 80, 40)
    assert d == 1 and borda == 172_305

def test_decisao_entrada_borda_de_baixo_com_venda():
    d, borda = decisao_entrada(172_299, 40, 90, [[172_300, 172_305]], 80, 40)
    assert d == -1 and borda == 172_300

def test_decisao_sem_agressao_dominante():
    assert decisao_entrada(172_305, 60, 59, [[172_300, 172_305]], 80, 40) == (0, None)

def test_decisao_volume_total_insuficiente():
    assert decisao_entrada(172_305, 30, 5, [[172_300, 172_305]], 80, 40) == (0, None)

def test_decisao_mid_longe_da_zona():
    assert decisao_entrada(172_400, 90, 40, [[172_300, 172_305]], 80, 40) == (0, None)

def test_decisao_campo_de_10_pts():
    assert decisao_entrada(172_315, 90, 40, [[172_300, 172_305]], 80, 40)[0] == 1
    assert decisao_entrada(172_316, 90, 40, [[172_300, 172_305]], 80, 40) == (0, None)

def test_decisao_venda_em_zona_estreita_dispara():
    assert decisao_entrada(172_305, 5, 90, [[172_300, 172_305]], 80, 40) == (-1, 172_300)
    assert decisao_entrada(172_305, 90, 5, [[172_300, 172_305]], 80, 40)[0] == 1

def test_decisao_compra_em_zona_larga():
    zona = [[172_300, 172_400]]
    assert decisao_entrada(172_400, 90, 5, zona, 80, 40) == (1, 172_400)
    assert decisao_entrada(172_300, 5, 90, zona, 80, 40) == (-1, 172_300)
    assert decisao_entrada(172_350, 90, 5, zona, 80, 40) == (0, None)

def test_amplitude_percentual_exige_minimo_de_pernadas():
    alvo, stop, n = amplitude_percentual([100, 101, 102])
    assert (alvo, stop, n) == (None, None, 0)

def test_amplitude_percentual_do_dado_real_curto():
    alvo, stop, n = amplitude_percentual(FIXTURE["mids"])
    assert n >= PERNADAS_MIN, f"zigzag corrigido acha >= {PERNADAS_MIN}; veio {n}"
    assert alvo is not None and stop is not None
    assert alvo > stop > 0, "alvo no p60 tem de ser maior que o stop no p30"
