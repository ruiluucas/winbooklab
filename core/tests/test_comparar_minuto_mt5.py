from __future__ import annotations

import calendar
import json
import sys
from datetime import datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import comparar_minuto_mt5 as cmm  # noqa: E402
from ponte_falsa_ticks import PonteFalsa, ponte_para_minuto, tick  # noqa: E402

QUANDO = datetime(2026, 12, 4, 11, 32)

def test_epoch_usa_timegm_e_nao_timestamp():
    ini, fim = cmm.minutos_brt(QUANDO)
    assert fim - ini == 60

    esperado = calendar.timegm(QUANDO.timetuple())
    assert ini == esperado, (
        f"epoch {ini} != timegm {esperado}: se virou "
        f"{datetime.utcfromtimestamp(ini):%H:%M} UTC, o fuso foi aplicado")

    assert datetime.utcfromtimestamp(ini).hour == 11
    assert datetime.utcfromtimestamp(ini).minute == 32
    assert datetime.utcfromtimestamp(fim - 1).minute == 32

def test_resposta_da_ponte_e_string_json_e_o_script_faz_loads():
    ponte = ponte_para_minuto(QUANDO, dentro=3, antes=2, depois=2)
    bruto = ponte.exposed_copy_ticks_from("WINZ26", 0, 10, 2)
    assert isinstance(bruto, str), "a ponte falsa tem de serializar como a real"
    assert json.loads(bruto)

    ini, fim = cmm.minutos_brt(QUANDO)
    r = cmm.do_mt5(ponte, "WINZ26", ini, fim)

    assert r["registros"] == 3, (
        f"contou {r['registros']} registros; esperados 3. Se o json.loads "
        f"nao rodou, cada caractere virou um 'tick' e o filtro zerou tudo")
    assert r["msc_distintos"] == 3
    assert r["volume_real"] == 6.0, "volume_real somado errado (3 x 2.0)"
    assert r["recebidos"] == 5, (
        f"a ponte entregou {r['recebidos']} ticks (3 dentro + 2 depois)")
    assert r["fora_do_minuto"] == 2, (
        f"esperados 2 ticks fora (os de depois), contou {r['fora_do_minuto']}")

def test_do_mt5_pede_flags_de_negocio_e_count_alto():
    ponte = ponte_para_minuto(QUANDO)
    ini, fim = cmm.minutos_brt(QUANDO)
    cmm.do_mt5(ponte, "WINZ26", ini, fim)

    simb, desde, count, flags = ponte.chamadas[-1]
    assert simb == "WINZ26"
    assert desde == ini, "a janela tem de comecar no inicio do minuto"
    assert flags == 2, "flags=2 e COPY_TICKS_TRADE: sem isso vem bid/ask puro"
    assert count >= 100_000, f"count {count} baixo demais para um payload"

def test_resposta_cheia_marca_truncamento():
    ini, _ = cmm.minutos_brt(QUANDO)
    ticks = [tick(ini * 1000 + k * 1000 + 1, 171000.0 + k, 1.0)
             for k in range(5)]
    ponte = PonteFalsa(ticks, mentir_no_truncamento=True)
    ponte.count_reportado = 5

    original = cmm.COUNT_MAX
    cmm.COUNT_MAX = 5
    try:
        r = cmm.do_mt5(ponte, "WINZ26", ini, ini + 60)
    finally:
        cmm.COUNT_MAX = original

    assert r["recebidos"] == 5
    assert r["truncou"] is True, (
        "resposta veio cheia e o ultimo tick esta dentro do minuto: tem de "
        "avisar que o numero e um piso")

def test_resposta_curta_nao_marca_truncamento():
    ponte = ponte_para_minuto(QUANDO, dentro=3)
    ini, fim = cmm.minutos_brt(QUANDO)
    r = cmm.do_mt5(ponte, "WINZ26", ini, fim)
    assert r["truncou"] is False, (
        "resposta curta NAO e truncamento — avisar aqui seria falso positivo")

def test_filtro_de_minuto_em_auditar_tops_usa_brt_na_leitura():
    import auditar_tops_mt5 as atm
    from datetime import timedelta, timezone
    BRT = timezone(timedelta(hours=-3))

    ini = calendar.timegm(datetime(2026, 12, 4, 11, 32).timetuple())

    lido = atm._hora_mt5(ini)
    assert (lido.hour, lido.minute) == (11, 32), (
        f"_hora_mt5 deu {lido:%H:%M}, esperado 11:32. Se deu 08:32, aplicar "
        f"offset BRT sobre um epoch que ja e hora de parede: o evento e "
        f"procurado 3 h antes e a janela sai vazia")

    assert atm._epoch_mt5(datetime(2026, 12, 4, 11, 32)) == ini, (
        "_epoch_mt5 nao e o inverso de _hora_mt5: a janela desloca")
    assert atm._epoch_mt5(atm._hora_mt5(ini)) == ini

    assert ini == 1796383920, f"epoch {ini} != 1796383920"
    assert hasattr(atm, "_hora_mt5"), (
        "auditar_tops_mt5 tem de expor `_hora_mt5` — leitura do epoch do MT5 "
        "como hora de parede, SEM aplicar offset")
