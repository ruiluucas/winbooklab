from __future__ import annotations

import pytest

from winbookcore.aplicacao.ligar_ponta import LigarPonta
from winbookcore.aplicacao.sessao import SessaoA9

class PontaFalsa:

    def __init__(self) -> None:
        self.preparou = self.iniciou = False

    def prepara(self):
        self.preparou = True

    def iniciar(self):
        self.iniciou = True

    def parar(self):
        pass

    def reassinar(self, qual: str):
        return {"ok": True, "qual": qual}

def _banco_fora():
    raise RuntimeError("conexao ao banco caiu")

@pytest.fixture()
def monta():
    def _monta(provedor):
        s = SessaoA9()
        lp = LigarPonta(s, PontaFalsa())
        lp.provedor = provedor
        return s, lp
    return _monta

def test_banco_fora_nao_marca_falha_na_ponte(monta):
    s, lp = monta(_banco_fora)
    r = lp.abrir("paper", None)

    assert r["ok"] is True
    assert s.ponte == "ligada"
    assert s.ponte_erro is None, (
        f"ponte ligada com erro residual {s.ponte_erro!r} — o app mostra "
        f"'falhou: mt5' com a captura rodando")

def test_banco_fora_ainda_liga_a_ponta(monta):
    s, lp = monta(_banco_fora)
    ponta = lp.ponta
    lp.abrir("paper", None)

    assert ponta.preparou is True
    assert ponta.iniciou is True
    assert s.ponte == "ligada"

def test_degradacao_do_aquecimento_vai_para_o_log(monta, caplog):
    _, lp = monta(_banco_fora)
    with caplog.at_level("WARNING"):
        lp.abrir("paper", None)

    texto = caplog.text
    assert "aquecimento sem historico" in texto
    assert "conexao ao banco caiu" in texto

def test_falha_real_da_ponte_continua_marcando_erro(monta):
    def prepara_quebrado():
        raise RuntimeError("ponte fora do ar")

    class PontaRuim(PontaFalsa):
        def prepara(self):
            raise RuntimeError("ponte fora do ar")

    s = SessaoA9()
    lp = LigarPonta(s, PontaRuim())
    lp.provedor = None
    r = lp.abrir("paper", None)

    assert r["ok"] is False
    assert s.ponte == "desligada"
    assert s.ponte_erro is not None
    assert "ponte fora do ar" in s.ponte_erro
