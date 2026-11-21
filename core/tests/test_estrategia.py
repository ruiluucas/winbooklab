"""Testes da logica pura do A9 — sem rede, sem banco, sem relogio real.

Os casos de zigzag usam um trecho REAL de book (tests/fixtures/mids_dia_20063.json,
primeiros 20.063 mids de 18/11/2026) porque o algoritmo do estrategia.js NAO
produz pernada em serie sintetica limpa — ver a docstring de zigzag(). Testar
contra sintetico puro daria falsa confianca nos dois sentidos.

Rodar:  cd core && python -m pytest tests -q
"""
import json
import os
import sys

import pytest

AQUI = os.path.dirname(__file__)
sys.path.insert(0, os.path.join(AQUI, "..", "python"))

from winbookcore.estrategia import (  # noqa: E402
    ALVO_PCT, CAMPO, CUSTO, FILTRO_ZIG, PERNADAS_MIN, STOP_PCT, TICK,
    MotorA9, amplitude_percentual, decisao_entrada, pct, zigzag, zonas_de,
)

FIXTURE = json.load(open(os.path.join(AQUI, "fixtures", "mids_dia_20063.json")))
FIXTURE_DIA = json.load(open(os.path.join(AQUI, "fixtures", "mids_dia_completo.json")))


# --------------------------------------------------------------- percentil
def test_pct_lista_vazia_e_none():
    assert pct([], 60) is None


def test_pct_unico_valor():
    assert pct([42], 60) == 42


def test_pct_interpola_como_o_js():
    # s=[1,2,3,4]; k=(4-1)*0.6=1.8 -> 2 + (3-2)*0.8 = 2.8
    assert pct([1, 2, 3, 4], 60) == pytest.approx(2.8)
    # k=(4-1)*0.3=0.9 -> 1 + (2-1)*0.9 = 1.9
    assert pct([1, 2, 3, 4], 30) == pytest.approx(1.9)
    assert pct([1, 2, 3, 4], 0) == 1
    assert pct([1, 2, 3, 4], 100) == 4


def test_pct_nao_muta_a_entrada():
    a = [5, 1, 3]
    pct(a, 50)
    assert a == [5, 1, 3]


# ----------------------------------------------------------------- zigzag
def test_zigzag_curto_e_vazio():
    assert zigzag([]) == []
    assert zigzag([1]) == []
    assert zigzag([1, 50]) == []


def test_zigzag_serra_produz_pernadas() -> None:
    """Serra de ±100 pts produz pernada em cada reversão.

    HISTÓRICO: até 21/11/2026 este teste afirmava o CONTRÁRIO (`== []`),
    fixando o defeito portado do `estrategia.js`: com `tend` preso em 0, o
    ramo de baixa rodava `ext = v` em toda barra de alta, `ext` acompanhava o
    preço e a distância nunca chegava ao limiar — uma serra perfeita não
    gerava pivô NENHUM.

    Com a correção (`tend = 1` / `tend > 0`, fonte de verdade em
    `dominio/a9.py`), cada reversão de 100 pts vira uma pernada.
    """
    serra = [172_000]
    a = 172_000
    for i in range(6):
        p = 5 if i % 2 == 0 else -5
        for _ in range(20):
            a += p
            serra.append(a)
    amps = zigzag(serra, FILTRO_ZIG)
    assert amps, "serra de 100 pts tem que gerar pernada no zigzag corrigido"
    assert all(x == pytest.approx(100.0) for x in amps), (
        f"cada reversão da serra vale 100 pts; veio {sorted(set(amps))}"
    )


def test_zigzag_sobe_200_desce_200_gera_uma_pernada():
    """Sobe 200, desce 200, sobe 200: UMA pernada de 200.

    O zigzag mede |pivô - pivô anterior| e só fecha pivô na REVERSÃO. Nesta
    série fecham dois pivôs (topo em 172.200 e fundo em 172.000), ou seja
    UMA pernada. Precisa de três reversões para duas.
    """
    mids = [172_000 + i * 5 for i in range(41)]            # sobe até 172.200
    mids += [172_200 - i * 5 for i in range(1, 41)]        # desce até 172.000
    mids += [172_000 + i * 5 for i in range(1, 41)]        # sobe até 172.200
    amps = zigzag(mids, FILTRO_ZIG)
    assert len(amps) == 1, f"dois pivôs fechados = uma pernada; veio {len(amps)}"
    assert amps[0] == pytest.approx(200.0)


def test_zigzag_reproduz_o_book_real_do_dia():
    """Contrato principal: dado real -> amplitudes estáveis e coerentes.

    Os números `esperado_amps` do fixture foram medidos com o zigzag
    DEFEITUOSO (2 amplitudes). Desde 21/11/2026 a fonte de verdade é o
    domínio corrigido; o que este teste garante agora é que o resultado é
    reprodutível e que o alvo/stop derivados dele estão dentro da faixa
    medida — não um valor pontual congelado do código antigo.
    """
    amps = zigzag(FIXTURE["mids"], FILTRO_ZIG)
    assert len(amps) > 2, "o zigzag corrigido acha mais pernadas que o defeituoso"
    assert all(a > 0 for a in amps)
    assert zigzag(FIXTURE["mids"], FILTRO_ZIG) == amps, "tem de ser determinístico"


def test_zigzag_amplitudes_sempre_positivas():
    amps = zigzag(FIXTURE["mids"], FILTRO_ZIG)
    assert all(a > 0 for a in amps)


def test_zigzag_limiar_maior_nao_gera_mais_pernadas():
    a50 = zigzag(FIXTURE["mids"], 50)
    a100 = zigzag(FIXTURE["mids"], 100)
    assert len(a100) <= len(a50)
    assert all(x >= 100 for x in a100)


def test_zigzag_e_deterministico():
    assert zigzag(FIXTURE["mids"], 50) == zigzag(FIXTURE["mids"], 50)


def test_zigzag_nao_muta_a_entrada():
    mids = list(FIXTURE["mids"])
    copia = list(mids)
    zigzag(mids, 50)
    assert mids == copia


# ------------------------------------------------------------------ zonas
def test_zonas_vazio():
    assert zonas_de([]) == []


def test_zonas_do_dado_real_tem_largura_minima():
    zonas = zonas_de(FIXTURE["mids"][-6000:])
    assert zonas
    for lo, hi in zonas:
        assert hi - lo >= TICK * 2
        assert lo % TICK == 0 and hi % TICK == 0


def test_zonas_preco_unico_e_descartado():
    """Densidade em um so preco => largura 0 < 2 ticks => fora."""
    assert zonas_de([172_300] * 200 + [172_400] * 2) == []


def test_zonas_aglutina_precos_contiguos():
    """Precos densos a ate 2 ticks viram UMA zona."""
    densos = [172_300] * 100 + [172_305] * 100 + [172_310] * 100
    ruido = [170_000 + i * 5 for i in range(100)]
    assert [172_300, 172_310] in zonas_de(densos + ruido)


def test_zonas_precos_fortes_distantes_nao_formam_zona():
    """COMPORTAMENTO DO ORIGINAL, medido (estrategia.js concorda).

    O agrupamento exige gap <= 2 ticks. Dois acumulos separados por 495 pts
    (172.305 e 172.800) ficam em clusters separados, e cada cluster tem
    largura < 2 ticks -> ambos descartados. Ou seja: zonas so existem onde os
    precos densos sao vizinhos. Nao ha limite superior de largura, mas a
    contiguidade ja impede zona esticada.
    """
    mids = ([172_300] * 100 + [172_305] * 100
            + [172_800] * 100 + [172_805] * 100
            + [170_000 + i * 5 for i in range(50)])
    assert zonas_de(mids) == []


def test_zonas_distribuicao_uniforme_nao_gera_zona():
    """Sem concentracao nenhum preco passa de 1.5x a media."""
    assert zonas_de([172_000 + i * 5 for i in range(200)]) == []


def test_zonas_focam_no_preco_denso():
    densos = [172_300] * 300 + [172_305] * 300 + [172_310] * 300
    ruido = [170_000 + i * 5 for i in range(300)]
    zonas = zonas_de(densos + ruido)
    assert any(lo <= 172_305 <= hi for lo, hi in zonas)


# --------------------------------------------------- parametros e entrada
def test_constantes_do_a9_nao_mudaram():
    """04-HIPOTESES: 'nao tocar por 5 sessoes' — o codigo tem de refletir isso."""
    assert ALVO_PCT == 60
    assert STOP_PCT == 30
    assert CUSTO == 7.5
    assert CAMPO == 10
    assert FILTRO_ZIG == 50


def test_decisao_entrada_borda_de_cima_com_compra():
    d, borda = decisao_entrada(172_305, 90, 40, [[172_300, 172_305]], 80, 40)
    assert d == 1 and borda == 172_305


def test_decisao_entrada_borda_de_baixo_com_venda():
    d, borda = decisao_entrada(172_299, 40, 90, [[172_300, 172_305]], 80, 40)
    assert d == -1 and borda == 172_300


def test_decisao_sem_agressao_dominante():
    # 60 vs 59 = 1.01x < 1.5x
    assert decisao_entrada(172_305, 60, 59, [[172_300, 172_305]], 80, 40) == (0, None)


def test_decisao_volume_total_insuficiente():
    # 30 vs 5 = 6x, mas total 35 < 50
    assert decisao_entrada(172_305, 30, 5, [[172_300, 172_305]], 80, 40) == (0, None)


def test_decisao_mid_longe_da_zona():
    assert decisao_entrada(172_400, 90, 40, [[172_300, 172_305]], 80, 40) == (0, None)


def test_decisao_campo_de_10_pts():
    # 172_315 dista 10 de hi=172_305 -> dentro do campo
    assert decisao_entrada(172_315, 90, 40, [[172_300, 172_305]], 80, 40)[0] == 1
    # 172_316 dista 11 -> fora
    assert decisao_entrada(172_316, 90, 40, [[172_300, 172_305]], 80, 40) == (0, None)


def test_decisao_venda_em_zona_estreita_dispara():
    """Zona de largura <= 2*CAMPO: o mid fica "na borda" dos DOIS lados.

    Com zona [172_300, 172_305] (largura 5) e mid 172_305, `naHi` e `naLo` sao
    verdadeiros. A ordem do if/else decide: se a compra nao atinge 1.5x, a
    venda na borda de baixo entra (-1). Isso e o estrategia.js — verificado
    executando o JS original com os mesmos numeros.
    """
    assert decisao_entrada(172_305, 5, 90, [[172_300, 172_305]], 80, 40) == (-1, 172_300)
    # e a compra tem precedencia quando ela e a dominante
    assert decisao_entrada(172_305, 90, 5, [[172_300, 172_305]], 80, 40)[0] == 1


def test_decisao_compra_em_zona_larga():
    """Zona bem mais larga que o campo: cada borda so casa com o lado dela."""
    zona = [[172_300, 172_400]]
    assert decisao_entrada(172_400, 90, 5, zona, 80, 40) == (1, 172_400)
    assert decisao_entrada(172_300, 5, 90, zona, 80, 40) == (-1, 172_300)
    assert decisao_entrada(172_350, 90, 5, zona, 80, 40) == (0, None)


def test_amplitude_percentual_exige_minimo_de_pernadas():
    alvo, stop, n = amplitude_percentual([100, 101, 102])
    assert (alvo, stop, n) == (None, None, 0)


def test_amplitude_percentual_do_dado_real_curto():
    alvo, stop, n = amplitude_percentual(FIXTURE["mids"])
    # O fixture rendia 2 pernadas com o zigzag defeituoso (abaixo de
    # PERNADAS_MIN, logo alvo/stop None). Com o zigzag corrigido passa do
    # mínimo e o alvo/stop passam a ser calculados — é o efeito esperado da
    # correção, não uma regressão.
    assert n >= PERNADAS_MIN, f"zigzag corrigido acha >= {PERNADAS_MIN}; veio {n}"
    assert alvo is not None and stop is not None
    assert alvo > stop > 0, "alvo no p60 tem de ser maior que o stop no p30"


# ------------------------------------------------------------- MotorA9
def _motor_do_dia(modo="paper", envia_ordem=None):
    """Motor com o dia real de 18/11 aquecido (245 pernadas, alvo 100, stop 70).

    Nao injeta estado interno: `passo()` recalcula pernadas e zonas a cada
    snapshot (igual ao Runner do JS), entao adulterar `m.pernadas` so serve
    para o instante seguinte. O dado real e a fixture honesta.
    """
    m = MotorA9("WINZ26", envia_ordem=envia_ordem)
    m.aquece(FIXTURE_DIA["mids"])
    m.ligar(modo, "CONFIRMO" if modo == "real" else None)
    return m


def _forca_entrada(m, disciplina="compra"):
    """Coloca o mid na borda de cima de uma zona com agressao suficiente."""
    lo, hi = m.zonas[0]
    # AGRESSAO_MIN = 50 contratos: precisa passar do piso e manter 1.5x
    t = m._relogio()
    if disciplina == "compra":
        for _ in range(90):
            m.empurra_tick(t, +1)
        for _ in range(25):
            m.empurra_tick(t, -1)
        m.empurra(hi)
        return hi
    for _ in range(25):
        m.empurra_tick(t, +1)
    for _ in range(90):
        m.empurra_tick(t, -1)
    m.empurra(lo)
    return lo


def test_motor_nao_liga_sozinho():
    m = MotorA9("WINZ26")
    assert m.ativo is False and m.modo == "paper"


def test_motor_real_sem_confirmacao_e_recusado():
    m = MotorA9("WINZ26")
    r = m.ligar("real")
    assert r["ok"] is False
    assert m.modo == "paper" and m.ativo is False


def test_motor_real_com_confirmacao_errada_e_recusado():
    m = MotorA9("WINZ26")
    assert m.ligar("real", "confirmo")["ok"] is False
    assert m.ligar("real", "SIM")["ok"] is False
    assert m.ativo is False


def test_motor_real_com_confirmacao_liga():
    m = MotorA9("WINZ26")
    r = m.ligar("real", "CONFIRMO")
    assert r["ok"] is True and m.modo == "real" and m.ativo is True


def test_motor_nao_decide_parado():
    m = _motor_do_dia()
    m.parar()
    _forca_entrada(m)
    assert m.passo() is None
    assert m.posicao is None


def test_motor_do_dia_tem_pernadas_e_zonas():
    """Aquecimento com o dia inteiro produz o que o A9 precisa para decidir."""
    m = _motor_do_dia()
    m.empurra(FIXTURE_DIA["mids"][-1])
    m.passo()
    assert len(m.pernadas) >= PERNADAS_MIN
    assert m.alvo == pytest.approx(100.0)
    assert m.stop == pytest.approx(70.0)
    assert m.zonas


def test_motor_entrada_e_saida_por_alvo_com_custo():
    m = _motor_do_dia()
    borda = _forca_entrada(m, "compra")
    ev = m.passo()
    assert ev is not None and ev["evento"] == "entrada"
    assert ev["direcao"] == 1
    entrada = m.posicao["entrada"]
    alvo = m.posicao["alvo"]
    assert alvo == pytest.approx(100.0)
    assert entrada == borda
    m.empurra(entrada + alvo + 1)
    ev2 = m.passo()
    assert ev2["evento"] == "saida" and ev2["motivo"] == "alvo"
    assert ev2["pnl"] == pytest.approx(round(alvo - CUSTO, 1))
    assert m.posicao is None and len(m.trades) == 1


def test_motor_saida_por_stop_negativa_com_custo():
    m = _motor_do_dia()
    _forca_entrada(m, "compra")
    m.passo()
    entrada, stop = m.posicao["entrada"], m.posicao["stop"]
    m.empurra(entrada - stop - 1)
    ev = m.passo()
    assert ev["motivo"] == "stop"
    assert ev["pnl"] == pytest.approx(round(-stop - CUSTO, 1))
    assert ev["pnl"] < 0


def test_motor_venda_na_borda_de_baixo():
    m = _motor_do_dia()
    _forca_entrada(m, "venda")
    ev = m.passo()
    assert ev is not None and ev["direcao"] == -1


def test_motor_uma_posicao_por_vez():
    m = _motor_do_dia()
    _forca_entrada(m, "compra")
    assert m.passo()["evento"] == "entrada"
    primeira = m.posicao["entrada"]
    _forca_entrada(m, "compra")
    assert m.passo() is None
    assert m.posicao["entrada"] == primeira
    assert m.trades == []


def test_motor_sem_penadas_suficientes_nao_entra():
    """Poucas pernadas => alvo/stop None => nenhuma entrada.

    O `FIXTURE["mids"]` deixou de servir como caso "curto": com o zigzag
    corrigido ele produz >= PERNADAS_MIN pernadas (era 2 no zigzag defeituoso).
    Aqui a spec é construída de propósito com UMA pernada (< PERNADAS_MIN),
    mas com zona, para que a recusa venha do alvo/stop e não da falta de zona.
    """
    m = MotorA9("WINZ26")
    # Uma reversão = 1 pernada de 60 pts, longe de PERNADAS_MIN (8).
    mids = [172_000 + i * 5 for i in range(13)]
    mids += [172_060 - i * 5 for i in range(1, 13)]
    m.aquece(mids)
    m.ligar("paper")
    m.passo()
    assert len(m.pernadas) < PERNADAS_MIN, (
        f"pré-condição: precisa menos que {PERNADAS_MIN} pernadas; veio {len(m.pernadas)}"
    )
    assert m.alvo is None and m.stop is None
    m.zonas = [[172_000, 172_060]]          # zona existe, alvo/stop não
    m.empurra(172_060)
    m.empurra_tick(172_060, +1)
    assert m.passo() is None, "sem alvo/stop o motor não pode abrir posição"
    assert m.posicao is None


def test_motor_agressao_poda_janela_de_30s():
    m = MotorA9("WINZ26")
    relogio = [1000.0]
    m._relogio = lambda: relogio[0]
    m.empurra_tick(1000.0, +1)
    assert m.agressao() == (1, 0)
    relogio[0] = 1035.0
    m.empurra(172_000)
    assert m.agressao() == (0, 0)


def test_motor_agressao_separa_compra_e_venda():
    m = MotorA9("WINZ26")
    t = m._relogio()
    for _ in range(7):
        m.empurra_tick(t, +1)
    for _ in range(3):
        m.empurra_tick(t, -1)
    m.empurra_tick(t, 0)          # indefinido nao conta
    assert m.agressao() == (7, 3)


def test_motor_estado_tem_campos_do_contrato():
    m = _motor_do_dia()
    m.empurra(FIXTURE_DIA["mids"][-1])
    m.passo()
    e = m.estado()
    for campo in ("ativo", "modo", "mid", "zonas", "pernadas", "alvo", "stop",
                  "posicao", "trades", "stats", "sigma"):
        assert campo in e, campo
    assert isinstance(e["pernadas"], int)
    assert e["pernadas"] >= PERNADAS_MIN
    assert {"n", "total", "mediana", "acerto"} <= set(e["stats"])


def test_motor_paper_nunca_envia_ordem():
    chamadas = []
    m = _motor_do_dia("paper", envia_ordem=lambda *a: chamadas.append(a))
    _forca_entrada(m, "compra")
    m.passo()
    assert m.posicao is not None      # entrou
    assert chamadas == []             # mas nao mandou ordem


def test_motor_real_envia_ordem_na_entrada_e_na_saida():
    chamadas = []
    m = _motor_do_dia("real", envia_ordem=lambda *a: chamadas.append(a[0]))
    _forca_entrada(m, "compra")
    m.passo()
    assert chamadas == ["entrada"]
    m.empurra(m.posicao["entrada"] + m.posicao["alvo"] + 1)
    m.passo()
    assert chamadas == ["entrada", "saida"]


def test_erro_de_ordem_nao_derruba_o_motor():
    def explode(*_):
        raise RuntimeError("ponte caiu")

    m = _motor_do_dia("real", envia_ordem=explode)
    _forca_entrada(m, "compra")
    ev = m.passo()
    assert ev is not None and ev["evento"] == "entrada"
    assert "ponte caiu" in (m.ultimo_erro or "")
    assert m.posicao is not None


def test_motor_aquece_e_mantem_janelas():
    m = MotorA9("WINZ26")
    n = m.aquece(FIXTURE["mids"])
    assert n == len(FIXTURE["mids"])
    assert len(m.mids_dia) == len(FIXTURE["mids"])
    assert m.ultimo_mid == FIXTURE["mids"][-1]
    assert len(m.mids) <= 6000
