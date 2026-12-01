"""Watchdog: o laço travado tem que ser detectado de FORA dele.

O ponto inteiro: se a detecção mora no laço, ela morre com o laço. Este
teste trava uma thread de verdade (`time.sleep` longo) e exige que o
watchdog — em outra thread — perceba.
"""
from __future__ import annotations

import os
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.infra.watchdog import Watchdog  # noqa: E402


def test_detecta_laco_travado():
    """Laço que para de bater é declarado travado, e só um aviso."""
    avisos = []
    wd = Watchdog(limite_s=0.2, intervalo_s=0.05,
                  ao_travar=lambda atraso: avisos.append(atraso))
    wd.iniciar()
    try:
        wd.bater()
        time.sleep(0.7)          # laço "travado": ninguém bate
        assert len(avisos) == 1, (
            f"{len(avisos)} avisos. Um travamento contínuo tem que gerar UM "
            f"aviso, não um por segundo — senão o log vira ruído e ninguém lê.")
        st = wd.stats()
        assert st["travado"] is True
        assert st["travamentos"] == 1
    finally:
        wd.parar()


def test_nao_avisa_com_laco_saudavel():
    """Batendo dentro do prazo, zero travamentos."""
    avisos = []
    wd = Watchdog(limite_s=0.5, intervalo_s=0.05,
                  ao_travar=lambda a: avisos.append(a))
    wd.iniciar()
    try:
        for _ in range(10):
            wd.bater()
            time.sleep(0.05)
        assert avisos == [], f"falso positivo: {avisos}"
        assert wd.stats()["travamentos"] == 0
    finally:
        wd.parar()


def test_registra_o_pior_atraso_real():
    """`maior_intervalo_s` mede a folga de verdade, não só 'está vivo'."""
    wd = Watchdog(limite_s=10.0, intervalo_s=0.05)
    wd.iniciar()
    try:
        wd.bater()               # primeiro: arma, NÃO mede o gap de boot
        wd.bater()               # segundo: intervalo ~0
        time.sleep(0.3)
        wd.bater()               # intervalo ~0,3 s
        time.sleep(0.05)
        maior = wd.stats()["maior_intervalo_s"]
        assert 0.25 <= maior <= 0.45, f"maior intervalo = {maior}"
    finally:
        wd.parar()


def test_volta_a_bater_limpa_o_estado_de_travado():
    """Depois de destravar, `travado` volta a False e o próximo travamento
    gera aviso novo — senão o vigia silencia para sempre após o primeiro."""
    avisos = []
    wd = Watchdog(limite_s=0.15, intervalo_s=0.03,
                  ao_travar=lambda a: avisos.append(a))
    wd.iniciar()
    try:
        wd.bater()
        time.sleep(0.4)          # travamento #1
        wd.bater()               # destravou
        time.sleep(0.05)
        assert wd.stats()["travado"] is False
        time.sleep(0.4)          # travamento #2
        assert len(avisos) == 2, f"{len(avisos)} avisos, esperado 2"
        assert wd.stats()["travamentos"] == 2
    finally:
        wd.parar()


def test_deteccao_usa_relogio_de_parede():
    """Relógio injetável: o watchdog não depende do event loop do asyncio.

    Se usasse `loop.time()` (que é `monotonic` do loop), pararia junto com
    ele — que é exatamente o modo de falha que o watchdog existe para pegar.
    """
    agora = [1000.0]
    avisos = []
    wd = Watchdog(limite_s=5.0, intervalo_s=0.02,
                  ao_travar=lambda a: avisos.append(a),
                  relogio=lambda: agora[0])
    wd.iniciar()
    try:
        wd.bater()
        agora[0] += 50.0         # só o relógio andou; nada dormiu
        time.sleep(0.2)
        assert len(avisos) == 1, "não detectou com o relógio injetado"
        assert abs(avisos[0] - 50.0) < 1.0
    finally:
        wd.parar()


def test_gap_de_boot_nao_polui_a_metrica():
    """Watchdog sobe ANTES do laço: o vão do boot não pode virar "pior atraso".

    Medido em 02/12: o painel mostrava `maior_intervalo_s: 2,103` para
    sempre, porque o gap entre iniciar o watchdog e o primeiro batimento
    era registrado como o pior intervalo. Um stall real de 3 s depois
    seria invisível — a métrica já estava em 2,1 e só subiria acima disso.
    """
    wd = Watchdog(limite_s=60.0, intervalo_s=0.05)
    wd.iniciar()
    try:
        time.sleep(0.3)          # vão de boot: ninguém bateu
        wd.bater()               # primeiro batimento arma, não mede regime
        time.sleep(0.05)
        st = wd.stats()
        assert st["maior_intervalo_s"] < 0.2, (
            f"o gap de boot entrou no regime: {st['maior_intervalo_s']}")
        assert st["boot_intervalo_s"] >= 0.25, (
            f"o gap de boot não foi registrado à parte: {st['boot_intervalo_s']}. "
            f"Ele é real e auditável — só não é regime.")
    finally:
        wd.parar()
