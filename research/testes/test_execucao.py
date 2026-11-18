"""Testes do simulador de execução.

O ponto que a spec exige: não assumir execução porque o preço tocou o nível.
E o contrato que eu adicionei: endurecer o perfil nunca melhora o resultado.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.execucao.simulador import (  # noqa: E402
    LivroParaExecucao, PerfilDeExecucao, custo_por_contrato, executa_mercado,
)

LADDER = ((2, 171_990, 20), (2, 171_985, 30), (2, 171_980, 50),
          (1, 172_000, 20), (1, 172_005, 30), (1, 172_010, 50))


def _livro():
    return LivroParaExecucao(LADDER, bid=171_990, ask=172_000)


def test_sem_fluxo_negociado_nao_executa():
    """A premissa central: tocar o nível não basta.

    Sem volume negociado durante a latência, a fila à sua frente não anda e
    a ordem não preenche — por mais que o preço esteja no nível.
    """
    r = executa_mercado(PerfilDeExecucao(), _livro(), direcao=1, qtd=1,
                        volume_negociado=0.0)
    assert r.qtd_executada == 0
    assert r.motivo == "nao_executada"


def test_fluxo_suficiente_executa_cheio():
    r = executa_mercado(PerfilDeExecucao(fracao_disponivel=0.25), _livro(),
                        direcao=1, qtd=1, volume_negociado=100.0)
    assert r.cheia
    assert r.preco_medio is not None
    assert r.preco_medio >= 172_000, "compra não pode executar abaixo do ask"


def test_execucao_parcial_quando_fluxo_nao_cobre():
    r = executa_mercado(PerfilDeExecucao(fracao_disponivel=0.05), _livro(),
                        direcao=1, qtd=10, volume_negociado=20.0)
    # 20 * 0.05 = 1 contrato disponível para 10 pedidos
    assert r.qtd_executada == 1
    assert r.motivo == "parcial"


def test_consumo_atravessa_niveis_e_piora_o_preco():
    """Pedir mais que o topo come o próximo nível: preço médio pior."""
    pequeno = executa_mercado(PerfilDeExecucao(fracao_disponivel=1.0,
                                               slippage_pts=0),
                              _livro(), direcao=1, qtd=5, volume_negociado=50)
    grande = executa_mercado(PerfilDeExecucao(fracao_disponivel=1.0,
                                              slippage_pts=0),
                             _livro(), direcao=1, qtd=45, volume_negociado=500)
    assert grande.preco_medio > pequeno.preco_medio


def test_venda_executa_no_bid_e_nao_no_ask():
    r = executa_mercado(PerfilDeExecucao(slippage_pts=0), _livro(),
                        direcao=-1, qtd=1, volume_negociado=100.0)
    assert r.preco_medio <= 171_990


def test_slippage_sempre_contra_o_cliente():
    base = PerfilDeExecucao(slippage_pts=0, estresse=1.0)
    com_slip = PerfilDeExecucao(slippage_pts=2, estresse=1.0)
    compra_base = executa_mercado(base, _livro(), 1, 1, 100)
    compra_slip = executa_mercado(com_slip, _livro(), 1, 1, 100)
    venda_base = executa_mercado(base, _livro(), -1, 1, 100)
    venda_slip = executa_mercado(com_slip, _livro(), -1, 1, 100)
    assert compra_slip.preco_medio > compra_base.preco_medio, "compra ficou barata"
    assert venda_slip.preco_medio < venda_base.preco_medio, "venda ficou cara"


# ------------------------------------------------- contrato de pessimismo
def _lucro_pts(perfil, direcao=1, qtd=1, fluxo=200.0):
    """Round trip: executa e depois sai no outro lado. Resultado em pontos."""
    entrada = executa_mercado(perfil, _livro(), direcao, qtd, fluxo)
    if entrada.qtd_executada == 0:
        return -999.0
    saida = executa_mercado(perfil, _livro(), -direcao, qtd, fluxo)
    if saida.qtd_executada == 0:
        return -999.0
    bruto = (saida.preco_medio - entrada.preco_medio) * direcao
    return bruto - custo_por_contrato(perfil)


def test_endurecer_o_perfil_nunca_melhora_o_resultado():
    """Se piorar a execução melhorar o lucro, há lookahead disfarçado."""
    base = PerfilDeExecucao(fracao_disponivel=0.5, slippage_pts=0.5)
    duro = base.mais_pessimista()
    for direcao in (1, -1):
        for qtd in (1, 3):
            pior = _lucro_pts(duro, direcao, qtd)
            bom = _lucro_pts(base, direcao, qtd)
            assert pior <= bom + 1e-9, (
                f"perfil mais pessimista melhorou o resultado "
                f"({pior:.2f} > {bom:.2f})")


def test_estresse_abaixo_de_1_e_recusado():
    """Afrouxar a premissa é overfitting de execução."""
    try:
        PerfilDeExecucao(estresse=0.8)
    except ValueError as e:
        assert "para PIOR" in str(e)
    else:
        raise AssertionError("aceitou estresse < 1.0")


def test_custo_negativo_e_recusado():
    try:
        PerfilDeExecucao(custo_lado_pts=-1)
    except ValueError:
        pass
    else:
        raise AssertionError("aceitou custo negativo")


def test_custo_round_trip_conta_os_dois_lados():
    p = PerfilDeExecucao(custo_lado_pts=0.15, estresse=1.0)
    assert abs(custo_por_contrato(p) - 0.30) < 1e-9
