from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))
sys.path.insert(0, str(CORE))

from main import CicloSemDado  # noqa: E402

def test_espera_cresce_entre_ciclos_consecutivos():
    c = CicloSemDado()
    esperas = [c.registra_falha() for _ in range(5)]

    assert esperas == sorted(esperas), f"espera não cresceu: {esperas}"
    assert esperas[0] < esperas[-1], (
        f"espera constante entre ciclos — é o defeito de 07/12 "
        f"(187 reaberturas em 40 min). Valores: {esperas}")

def test_para_de_reabrir_depois_do_teto():
    c = CicloSemDado()
    n = 0
    while c.deve_reabrir():
        c.registra_falha()
        n += 1
        assert n <= 100, "nunca desiste — é o defeito original"

    assert n > 1, "desistiu na primeira tentativa; silêncio curto precisa de retry"
    assert not c.deve_reabrir(), "continua reabrindo depois do teto"

def test_dado_novo_reseta_o_backoff():
    c = CicloSemDado()
    for _ in range(5):
        c.registra_falha()
    assert c.deve_reabrir() is False or c.espera_atual_s() > 10, "não escalou"

    c.registra_sucesso()

    assert c.espera_atual_s() == c.espera_inicial_s(), (
        f"não voltou ao primeiro degrau após dado novo: {c.espera_atual_s()}")
    assert c.deve_reabrir() is True, "ficou travado depois de voltar o dado"

def test_teto_nunca_ultrapassa_o_maximo():
    c = CicloSemDado()
    for _ in range(60):
        c.registra_falha()
    assert c.espera_atual_s() <= c.espera_teto_s(), (
        f"espera {c.espera_atual_s()} passou do teto {c.espera_teto_s()}")
