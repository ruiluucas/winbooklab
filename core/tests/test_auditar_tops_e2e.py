from __future__ import annotations

import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import auditar_tops_mt5 as atm  # noqa: E402
import rpyc  # noqa: E402,F401  — o modulo importa no main, nao aqui
from ponte_falsa_ticks import PonteFalsa, ponte_do_caso_real  # noqa: E402

class _ConexaoFalsa:
    def __init__(self, root):
        self.root = root

    def close(self):
        pass

def _roda(ponte, monkeypatch, capsys):
    import rpyc as _rpyc
    monkeypatch.setattr(_rpyc, "connect",
                        lambda *a, **k: _ConexaoFalsa(ponte), raising=True)
    codigo = atm.main()
    return codigo, capsys.readouterr().out

def test_ponta_a_ponta_acha_os_dois_extremos_e_imprime_m1_e_d1(monkeypatch, capsys):
    ponte = ponte_do_caso_real()
    codigo, saida = _roda(ponte, monkeypatch, capsys)

    assert codigo == 0, f"main() saiu com {codigo}\n{saida}"

    assert "WINZ26" in saida

    assert "o precio 172,630 APARECE no feed do MT5? SIM" in saida, (
        "HIGH 172.630 nao foi achado. Se a saida diz 'SEM tick do MT5 nessa "
        "janela', o fuso da LEITURA esta defasado 3 h.\n" + saida)
    assert "o precio 170,635 APARECE no feed do MT5? SIM" in saida, (
        "LOW 170.635 nao foi achado — mesmo defeito de fuso.\n" + saida)

    assert "  04/12 11:32:09.000  last= 172,630" in saida, (
        "a linha do tick do HIGH nao saiu como 04/12 11:32:09 — se saiu "
        "08:32:09, a leitura aplicou offset -03 sobre um epoch que JA e hora "
        "de parede.\n" + saida)
    assert "  04/12 09:32:31.000  last= 170,635" in saida, (
        "a linha do tick do LOW nao saiu como 04/12 09:32:31\n" + saida)

    assert "04/12 09:32" in saida, "a barra M1 de 09:32 nao foi impressa"
    assert "04/12 11:32" in saida, "a barra M1 de 11:32 nao foi impressa"
    assert "170,635" in saida or "170.635" in saida or "170635" in saida

    assert "04/12" in saida, "a barra D1 de 04/12 nao foi impressa"

    assert "13:00" not in saida, (
        "a M1 das 13:00 vazou pelo filtro de (9|11):32.\n" + saida)

def test_intervalo_de_copy_rates_e_o_dia_inteiro_em_timegm(monkeypatch, capsys):
    import calendar
    from datetime import datetime

    ponte = ponte_do_caso_real()
    _roda(ponte, monkeypatch, capsys)

    assert ponte.chamadas_rates, "copy_rates_range nunca foi chamado"
    usa_dia, tf, de, ate = ponte.chamadas_rates[0]
    esperado_de = calendar.timegm(datetime(2026, 12, 4, 0, 0).timetuple())
    esperado_ate = calendar.timegm(datetime(2026, 12, 5, 0, 0).timetuple())

    assert de == esperado_de, (
        f"inicio {de} != {esperado_de} (04/12 00:00 em timegm) — intervalo "
        f"montado com fuso aplicado")
    assert ate == esperado_ate, (
        f"fim {ate} != {esperado_ate} (05/12 00:00 em timegm)")
    assert tf in (1, 16408)

def test_copy_ticks_recebe_epoch_de_parede(monkeypatch, capsys):
    import calendar
    from datetime import datetime

    ponte = ponte_do_caso_real()
    _roda(ponte, monkeypatch, capsys)

    alvos = {ini + off for (_, ini, _, _) in ponte.chamadas for off in (0,)}
    esperado_high = calendar.timegm(
        datetime(2026, 12, 4, 11, 32, 6).timetuple())
    esperado_low = calendar.timegm(
        datetime(2026, 12, 4, 9, 32, 28).timetuple())

    assert esperado_high in alvos, (
        f"a janela do HIGH deveria comecar em {esperado_high} "
        f"(11:32:06 de parede). Recebido: {sorted(alvos)}")
    assert esperado_low in alvos, (
        f"a janela do LOW deveria comecar em {esperado_low} "
        f"(09:32:28 de parede). Recebido: {sorted(alvos)}")
