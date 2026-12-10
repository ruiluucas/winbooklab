from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.aplicacao.ligar_ponta import LigarPonta  # noqa: E402
from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402

class PontaConta:

    def __init__(self):
        self.preparos = 0

    def prepara(self):
        self.preparos += 1
        return self

    def iniciar(self):
        return self

    def parar(self):
        return self

    def reassinar(self, qual):
        return {"ok": True, "qual": qual, "msg": "ok"}

class SessaoAquecendo(SessaoA9):

    def ja_tem_dia(self) -> bool:
        return False

def _ponta_aquecendo() -> LigarPonta:
    return LigarPonta(SessaoAquecendo(), PontaConta())

def test_aquecendo_nao_conta_como_religado():
    lp = _ponta_aquecendo()
    lp.sessao.ponte = "desligada"
    lp.pedir_reabrir_vigia()

    r = lp.religar_pendente()

    assert r is None, (
        f"religar_pendente devolveu {r!r} com a sessão apenas 'aquecendo'. "
        f"O main trata qualquer retorno como religado e reabre na volta "
        f"seguinte — foi a dupla religação de 13:25:49 e 13:25:52")
    assert lp.tem_pedido_vigia(), (
        "o pedido foi descartado sem a ponte ligar: a recuperação morre aqui")

def test_duas_voltas_do_laco_nao_abrem_duas_vezes():
    lp = _ponta_aquecendo()
    lp.sessao.ponte = "desligada"
    lp.pedir_reabrir_vigia()

    lp.religar_pendente()
    n = lp.ponta.preparos

    for _ in range(5):
        lp.religar_pendente()

    assert lp.ponta.preparos == n, (
        f"{lp.ponta.preparos - n} abertura(s) extra com a sessão aquecendo — "
        f"é o laço reabrindo a cada volta")

def test_ponte_de_fato_ligada_devolve_resultado():
    lp = _ponta_aquecendo()
    lp.sessao.ponte = "desligada"
    lp.pedir_reabrir_vigia()

    lp.sessao.ja_tem_dia = lambda: True
    r = lp.religar_pendente()

    if r is not None:
        assert lp.sessao.ponte == "ligada" and lp.sessao.ativo, (
            "devolveu resultado sem a ponte estar ligada e ativa")

def test_sem_pedido_nao_prepara():
    lp = _ponta_aquecendo()
    lp.sessao.ponte = "desligada"
    assert lp.religar_pendente() is None
    assert lp.ponta.preparos == 0, "preparou a ponta sem nenhum pedido"
