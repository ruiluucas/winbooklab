from __future__ import annotations

import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.ligar_ponta import LigarPonta, PontaDeMercado  # noqa: E402
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402

class PontaFake:

    def __init__(self, resposta=None, levanta=False):
        self.resposta = resposta or {"ok": True, "qual": "tick", "msg": "ok"}
        self.levanta = levanta
        self.chamadas: list[str] = []

    def prepara(self):
        return self

    def iniciar(self):
        return self

    def parar(self):
        return self

    def reassinar(self, qual):
        self.chamadas.append(qual)
        if self.levanta:
            raise RuntimeError("ponte caiu no meio")
        return self.resposta

class PontaSemReassinar:

    def prepara(self):
        return self

    def iniciar(self):
        return self

    def parar(self):
        return self

def test_ligar_ponta_tem_reassinar():
    lp = LigarPonta(SessaoA9("WINZ26"), PontaFake())
    assert hasattr(lp, "reassinar")
    assert callable(lp.reassinar)

def test_reassinar_delega_ao_coletor():
    ponta = PontaFake()
    lp = LigarPonta(SessaoA9("WINZ26"), ponta)
    r = lp.reassinar("tick")
    assert r["ok"] is True
    assert ponta.chamadas == ["tick"], "tem de chegar no coletor"

@pytest.mark.parametrize("qual", ["book", "tick"])
def test_reassinar_aceita_os_dois_fluxos(qual):
    ponta = PontaFake()
    lp = LigarPonta(SessaoA9("WINZ26"), ponta)
    lp.reassinar(qual)
    assert ponta.chamadas == [qual]

def test_reassinar_nao_levanta_quando_o_coletor_falha():
    lp = LigarPonta(SessaoA9("WINZ26"), PontaFake(levanta=True))
    r = lp.reassinar("tick")
    assert r["ok"] is False
    assert "ponte caiu" in r["msg"]

def test_reassinar_sem_ponta_responde_em_vez_de_explodir():
    lp = LigarPonta(SessaoA9("WINZ26"), None)
    r = lp.reassinar("book")
    assert r["ok"] is False
    assert "sem ponta" in r["msg"]

def test_reassinar_ponta_sem_o_metodo_e_reportado():
    lp = LigarPonta(SessaoA9("WINZ26"), PontaSemReassinar())
    r = lp.reassinar("tick")
    assert r["ok"] is False
    assert "nao suporta" in r["msg"]

def test_protocolo_declara_reassinar():
    assert "reassinar" in dir(PontaDeMercado)

def test_coletor_real_satisfaz_o_protocolo():
    from winbookcore.adaptadores.coletor import Coletor
    for nome in ("prepara", "iniciar", "parar", "reassinar"):
        assert hasattr(Coletor, nome), f"Coletor sem {nome}"
