
from __future__ import annotations

import pytest

from winbookcore.adaptadores import coletor as mod
from winbookcore.dominio.recuperacao_fita import CursorDeRecuperacao

class CoberturaFalsa:

    def __init__(self, valor=None, quebra_escrita=False, quebra_leitura=False):
        self.valor = valor
        self.gravacoes: list[int] = []
        self.quebra_escrita = quebra_escrita
        self.quebra_leitura = quebra_leitura

    def ler_cobertura(self, symbol):
        if self.quebra_leitura:
            raise ConnectionError("banco fora")
        return self.valor

    def gravar_cobertura(self, symbol, ultimo_s):
        if self.quebra_escrita:
            raise ConnectionError("banco fora")
        self.valor = ultimo_s
        self.gravacoes.append(ultimo_s)

@pytest.fixture(autouse=True)
def cursor_limpo():
    mod.zerar_recuperacao_para_teste()
    yield
    mod.zerar_recuperacao_para_teste()

def test_boot_adota_o_ponto_gravado():
    agora = 1_796_383_200
    semear = agora - 32
    cobertura = CoberturaFalsa(valor=semear)

    resultado = mod.semear_cobertura(cobertura, "WINZ26", agora)

    assert resultado == semear
    assert mod.cursor_de_recuperacao().ultimo_coberto_s == semear, (
        "o cursor nao adotou o ponto do banco — o furo segue orfao, que e o "
        "defeito que este arquivo existe para impedir")

    plano = mod.cursor_de_recuperacao().planejar(agora)
    assert plano.precisa_pedir
    assert sum(i.duracao_s for i in plano.intervalos) == 31

def test_boot_sem_registro_nao_semeia():
    assert mod.semear_cobertura(CoberturaFalsa(valor=None), "WINZ26",
                                1_796_383_200) is None
    assert mod.cursor_de_recuperacao().ultimo_coberto_s == 0

def test_registro_no_futuro_e_ignorado():
    agora = 1_796_383_200
    cobertura = CoberturaFalsa(valor=agora + 10_000)

    assert mod.semear_cobertura(cobertura, "WINZ26", agora) is None
    assert mod.cursor_de_recuperacao().ultimo_coberto_s == 0, (
        "cursor no futuro: `planejar()` calcularia intervalo negativo e o "
        "coletor nunca mais recuperaria nada")

def test_registro_velho_demais_nao_e_recuperado_sozinho():
    agora = 1_796_383_200
    cobertura = CoberturaFalsa(valor=agora - 7_200)

    assert mod.semear_cobertura(cobertura, "WINZ26", agora,
                                janela_max_s=3600) is None
    assert mod.cursor_de_recuperacao().ultimo_coberto_s == 0

def test_leitura_que_falha_nao_derruba_o_boot():
    assert mod.semear_cobertura(CoberturaFalsa(quebra_leitura=True),
                                "WINZ26", 1_796_383_200) is None

def test_grava_uma_vez_por_segundo_nao_por_lote():
    c = CursorDeRecuperacao()
    escritas = []
    for _ in range(20):
        c.marcar_coberto(1_796_383_200)
        v = c.a_persistir()
        if v is not None:
            escritas.append(v)
            c.marcou_persistido(v)

    assert escritas == [1_796_383_200], f"gravou {len(escritas)}x no mesmo segundo"

    c.marcar_coberto(1_796_383_201)
    assert c.a_persistir() == 1_796_383_201

def test_falha_de_escrita_nao_anda_o_cursor():
    c = CursorDeRecuperacao()
    c.marcar_coberto(1_796_383_200)

    falhou = c.a_persistir()
    assert falhou == 1_796_383_200

    assert c.a_persistir() == 1_796_383_200, (
        "depois de uma falha o cursor andou — o valor daquele segundo nunca "
        "seria gravado, e no proximo boot o furo comecaria um segundo antes")

def test_semear_nao_regrava_o_que_veio_do_banco():
    c = CursorDeRecuperacao()
    c.semear(1_796_383_200)
    assert c.a_persistir() is None, (
        "todo boot reescreveria a mesma linha antes do primeiro segundo novo")

def test_semear_nunca_recua():
    c = CursorDeRecuperacao()
    c.semear(1_796_383_500)
    c.semear(1_796_383_200)
    assert c.ultimo_coberto_s == 1_796_383_500
