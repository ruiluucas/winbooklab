"""Testes do contrato de experimento.

O que importa aqui: impedir que o pesquisador (humano ou agente) afrouxe as
regras depois de ver o resultado.
"""
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from wbl_research.experimento import (  # noqa: E402
    EspacoDeBusca, Journal, Parametro, PlanoDeExperimento, hash_de,
)

import random  # noqa: E402


def _param(nome="alvo_pct", lo=40, hi=80, **kw):
    return Parametro(nome=nome, minimo=lo, maximo=hi, unidade="percentil",
                     justificativa="p60 das pernadas do dia", **kw)


def _espaco(*params, max_comb=200):
    return EspacoDeBusca(parametros=tuple(params or (_param(),)),
                         max_combinacoes=max_comb)


def _plano(**kw):
    base = dict(
        nome="a9-baseline", hipotese="o A9 tem expectativa líquida > 0",
        espaco=_espaco(),
        criterios={"ruina_max": 0.01, "drawdown_max": 0.20,
                   "folga_margem_min": 2.0},
        dados={"dias": ["2026-11-16"]}, semente=1)
    base.update(kw)
    return PlanoDeExperimento(**base)


# --------------------------------------------------------- parâmetro
def test_parametro_sem_justificativa_e_recusado():
    """Parâmetro sem fundamento microestrutural é overfitting com outro nome."""
    with pytest.raises(ValueError, match="justificativa"):
        Parametro(nome="x", minimo=1, maximo=2, unidade="u", justificativa="  ")


def test_parametro_com_range_invertido_e_recusado():
    with pytest.raises(ValueError):
        Parametro(nome="x", minimo=5, maximo=1, unidade="u", justificativa="j")


def test_custo_com_piso_zero_e_recusado():
    """Custo zero gera alpha que não existe: o piso é do espaço, não da moral."""
    p = Parametro(nome="custo", minimo=0, maximo=10, unidade="pts",
                  justificativa="B3 + corretagem")
    with pytest.raises(ValueError, match="custo"):
        EspacoDeBusca(parametros=(p,))


def test_amostragem_respeita_range_e_discretos():
    rng = random.Random(0)
    p = _param(lo=40, hi=80, discreto=True)
    vals = {p.amostra(rng) for _ in range(200)}
    assert all(40 <= v <= 80 for v in vals)
    assert all(v == int(v) for v in vals), "discreto devolveu fracionário"


# ------------------------------------------------------------- espaço
def test_espaco_vazio_e_recusado():
    with pytest.raises(ValueError):
        EspacoDeBusca(parametros=())


def test_parametro_duplicado_e_recusado():
    with pytest.raises(ValueError, match="duplicado"):
        _espaco(_param("a"), _param("a"))


def test_hash_do_espaco_ignora_ordem_de_insercao_do_dict_amostrado():
    """Duas amostras com os mesmos valores hasheiam igual."""
    a = {"alvo_pct": 60, "stop_pct": 30}
    b = {"stop_pct": 30, "alvo_pct": 60}
    assert hash_de(a) == hash_de(b)


# -------------------------------------------------------------- plano
def test_plano_sem_hipotese_e_recusado():
    with pytest.raises(ValueError, match="hipótese"):
        _plano(hipotese="   ")


def test_plano_sem_criterios_e_recusado():
    with pytest.raises(ValueError, match="critérios"):
        _plano(criterios={})


@pytest.mark.parametrize("faltando", ["ruina_max", "drawdown_max",
                                      "folga_margem_min"])
def test_plano_sem_criterio_de_sobrevivencia_e_recusado(faltando):
    """"Configuráveis, mas obrigatórios": a ausência não é opcional."""
    c = {"ruina_max": 0.01, "drawdown_max": 0.20, "folga_margem_min": 2.0}
    del c[faltando]
    with pytest.raises(ValueError, match="sobrevivência"):
        _plano(criterios=c)


def test_plano_hash_muda_se_o_criterio_mudar():
    """É isto que detecta "afrouxei o portão depois de ver o resultado"."""
    a = _plano()
    c = dict(a.criterios)
    c["drawdown_max"] = 0.80
    b = _plano(criterios=c)
    assert a.hash() != b.hash()


def test_plano_hash_muda_se_o_espaco_mudar():
    a = _plano()
    b = _plano(espaco=_espaco(_param(lo=40, hi=90)))
    assert a.hash() != b.hash()


def test_plano_hash_e_estavel_para_o_mesmo_conteudo():
    a = _plano()
    b = _plano(criado_em=a.criado_em)
    assert a.hash() == b.hash()


# ------------------------------------------------------------ journal
def test_journal_registra_e_conta_todas_as_tentativas():
    with tempfile.TemporaryDirectory() as d:
        j = Journal(os.path.join(d, "j.jsonl"))
        assert j.tentativas_declaradas() == 0
        for i in range(5):
            j.registrar({"plano_hash": "abc", "tentativa": i,
                         "parametros": {"alvo_pct": 60 + i},
                         "metrica": 0.1, "aprovado": False, "motivos": []})
        assert j.tentativas_declaradas() == 5
        assert j.contar("abc") == 5
        assert j.contar("outro") == 0


def test_journal_preserva_tentativas_ruins():
    """O journal conta o que de fato rodou — inclusive o que deu errado.

    Se só as boas entrassem, o denominador da deflação mentiria a favor.
    """
    with tempfile.TemporaryDirectory() as d:
        j = Journal(os.path.join(d, "j.jsonl"))
        j.registrar({"plano_hash": "p", "aprovado": False,
                     "motivos": ["expectativa"]})
        j.registrar({"plano_hash": "p", "aprovado": True, "motivos": []})
        assert j.tentativas_declaradas() == 2
        assert j.ler()[0]["aprovado"] is False


def test_journal_nao_tem_como_apagar():
    """Append-only por contrato: não existe método de remoção."""
    for nome in ("apagar", "remover", "limpar", "truncar", "resetar"):
        assert not hasattr(Journal, nome), f"journal permite {nome}()"
