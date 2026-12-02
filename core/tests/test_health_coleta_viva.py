"""Healthcheck contamina: socket aberto NÃO é coleta viva.

Contexto (auditoria 02/12/2026, 2ª passada)
    O healthcheck do compose era:

        socket.create_connection(('127.0.0.1', 8765)) ; s.close()

    Isso passa com o WebSocket aberto e a coleta morta há horas. Este projeto
    já foi enganado exatamente assim em 23/11/2026: 130.520 ticks parados
    desde 10:04 e a tela parecendo saudável.

Por que estes testes existem
    Um healthcheck não testado é pior que nenhum: dá confiança falsa e o
    operador para de olhar o dado. Cada caso abaixo trava uma forma de a
    coleta morrer COM o socket respondendo.

NÃO congelar o limite: `IDADE_MAX_S` vem do ambiente de propósito. O que os
testes exigem é a RELAÇÃO (idade acima do limite reprova), não o número 120.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]


def _carrega():
    """Importa scripts/health_core.py, que não é pacote."""
    caminho = RAIZ / "scripts" / "health_core.py"
    spec = importlib.util.spec_from_file_location("health_core", caminho)
    mod = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(mod)
    return mod


def test_socket_aberto_com_coleta_parada_reprova():
    """O caso que motivou tudo: WS no ar, dado velho.

    Contra o healthcheck antigo (`create_connection`) este cenário passaria.
    """
    h = _carrega()
    h.IDADE_MAX_S = 120.0
    dados = {"stats": {"idade_tick_s": 900.0, "idade_book_s": 900.0,
                       "tick_ok": False, "book_ok": False}}
    ok, motivo = h.avaliar(dados)
    assert ok is False
    assert "sem atualizar" in motivo, motivo


def test_coleta_viva_aprova():
    h = _carrega()
    h.IDADE_MAX_S = 120.0
    dados = {"stats": {"idade_tick_s": 0.4, "idade_book_s": 0.9,
                       "tick_ok": True, "book_ok": True}}
    ok, motivo = h.avaliar(dados)
    assert ok is True, motivo


def test_nunca_recebeu_reprova_mesmo_recente():
    """`None` = nunca chegou. Não é zero segundos.

    Se `None` virasse 0, o health acharia "fresquíssimo" um core que não
    recebeu nada desde o boot — o pior falso positivo possível.
    """
    h = _carrega()
    dados = {"stats": {"idade_tick_s": None, "idade_book_s": None}}
    ok, motivo = h.avaliar(dados)
    assert ok is False
    assert "nunca" in motivo or "nenhum" in motivo, motivo


def test_um_canal_morto_basta_para_reprovar():
    """Book vivo + tick morto não é saudável: sem tick não há tape."""
    h = _carrega()
    h.IDADE_MAX_S = 120.0
    dados = {"stats": {"idade_tick_s": None, "idade_book_s": 0.5,
                       "tick_ok": False, "book_ok": True}}
    ok, motivo = h.avaliar(dados)
    assert ok is False
    assert "tick" in motivo, motivo


def test_limite_vem_do_operador_nao_do_codigo():
    """Mudar o limite muda o veredito — é isso que permite paper != real."""
    h = _carrega()
    dados = {"stats": {"idade_tick_s": 10.0, "idade_book_s": 10.0,
                       "tick_ok": True, "book_ok": True}}
    h.IDADE_MAX_S = 60.0
    assert h.avaliar(dados)[0] is True
    h.IDADE_MAX_S = 5.0
    assert h.avaliar(dados)[0] is False
