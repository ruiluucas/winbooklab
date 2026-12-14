from __future__ import annotations

import os
import sys
from datetime import datetime, timezone

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.mercado import Snapshot  # noqa: E402
from winbookcore.dominio.microestrutura import (  # noqa: E402
    AGRESSAO_MIN_ABSORCAO, LeituraFluxo, absorcao, exaustao,
)
from winbookcore.dominio.rastreador import RastreadorMicroestrutura  # noqa: E402

def _leitura(**kw):
    base = dict(vol_compra=0.0, vol_venda=0.0, preco_ini=170_000.0,
                preco_fim=170_000.0, q_bid=50.0, q_bid_antes=50.0,
                q_ask=50.0, q_ask_antes=50.0, ofi_1s=0.0,
                p_bid=169_995.0, p_bid_antes=169_995.0,
                p_ask=170_005.0, p_ask_antes=170_005.0,
                recomposicao_bid=0.0, recomposicao_ask=0.0)
    base.update(kw)
    return LeituraFluxo(**base)

class _Base:
    """Rastreador com fluxo e zona montados a mão.

    `_fluxo` (t, lado, volume, preco) carrega as duas janelas: a atual
    [t-3, t] e a anterior [t-6, t-3). O detector lê as faixas por
    timestamp — nada de base capturada em instante arbitrário. A zona vem
    do perfil de sessão (POC em 100.000): sem zona o detector sai antes
    de qualquer regra e o teste passaria por motivo errado.

    `_mids` também é montado à mão: `delta_mid_ant` sai da faixa
    [t-6, t-3) e sem a amostra inicial o impulso prévio seria zero.
    """

    T0 = 1_800_000_000.0

    def __init__(self, compra: float, venda: float,
                 base_compra: float, base_venda: float, ofi_1s: float,
                 mercado: dict | None = None,
                 delta_mid_ant: float = 0.0) -> None:
        lb = {"mid": 100_000.0, "q_ask": 100, "q_ask_antes": 100,
              "q_bid": 100, "q_bid_antes": 100,
              "p_ask": 100_005.0, "p_ask_antes": 100_005.0,
              "p_bid": 99_995.0, "p_bid_antes": 99_995.0}
        lb.update(mercado or {})
        self.r = RastreadorMicroestrutura(janela_fluxo_s=3.0)
        self.r.sessao.soma(100_000.0, 10.0, 1)
        t = self.T0
        self.r._ts_ultimo = t
        self.r._fluxo.append((t - 4.0, 1, base_compra, 100_000.0))
        self.r._fluxo.append((t - 4.0, -1, base_venda, 100_000.0))
        self.r._fluxo.append((t - 0.5, 1, compra, 100_000.0))
        self.r._fluxo.append((t - 0.5, -1, venda, 100_000.0))
        self.r._mids.append((t - 5.0, lb["mid"] - delta_mid_ant))
        self.r._mids.append((t - 4.0, lb["mid"]))
        self.r._mid_ini_janela = lb["mid"]
        self.r._ultimo_q_bid = float(lb["q_bid_antes"])
        self.r._ultimo_q_ask = float(lb["q_ask_antes"])
        self.r._ultimo_p_bid = float(lb["p_bid_antes"])
        self.r._ultimo_p_ask = float(lb["p_ask_antes"])
        self.r.ofi._t_fila.append(t)
        self.r.ofi._v_fila.append(ofi_1s)
        self.r._ultimo_snap = Snapshot(
            ts=datetime.fromtimestamp(t, tz=timezone.utc), t_recv_ns=0,
            bid=lb["mid"] - 2.5, ask=lb["mid"] + 2.5,
            ladder=((2, int(lb["p_bid"]), lb["q_bid"]),
                    (1, int(lb["p_ask"]), lb["q_ask"])))
        self.r._atualiza_detectores()

# ---------------------------------------------------------------- exaustao

@pytest.mark.parametrize("ofi", [-1.0, -50.0])
def test_exaustao_nao_dispara_em_mercado_parado(ofi):
    """Sem negócio na janela não há exaustão: não há fluxo para esgotar."""
    assert exaustao(_leitura(ofi_1s=ofi), 5.0, agressao_antes=0.0) is None

def test_exaustao_nao_dispara_com_fluxo_migalha():
    """1x0 contra base 2 não é exaustão de onda: é ausência de negócio."""
    l = _leitura(vol_compra=1.0, vol_venda=0.0, ofi_1s=-1.0)
    assert exaustao(l, 5.0, agressao_antes=2.0) is None

def test_exaustao_empate_nao_dispara_alta():
    l = _leitura(vol_compra=20.0, vol_venda=20.0, ofi_1s=-40.0,
                 delta_mid_ant=5.0)
    assert exaustao(l, 5.0, agressao_antes=400.0) is None

def test_exaustao_exige_queda_de_agressao():
    l = _leitura(vol_compra=300.0, vol_venda=100.0, ofi_1s=-40.0,
                 delta_mid_ant=5.0)
    assert exaustao(l, 5.0, agressao_antes=400.0) is None

def test_exaustao_precisa_de_zona():
    l = _leitura(vol_compra=30.0, vol_venda=5.0, ofi_1s=-40.0,
                 delta_mid_ant=5.0)
    assert exaustao(l, 80.0, agressao_antes=400.0) is None

def test_exaustao_precisa_de_piso_de_250():
    """Base de 200 abaixo do piso: não é onda grande o bastante."""
    l = _leitura(vol_compra=30.0, vol_venda=5.0, ofi_1s=-40.0,
                 delta_mid_ant=5.0)
    assert exaustao(l, 5.0, agressao_antes=200.0) is None

def test_exaustao_exige_impulso_previo_de_5_pts():
    """Sem deslocamento de mid na janela anterior não há o que esgotar."""
    l = _leitura(vol_compra=30.0, vol_venda=5.0, ofi_1s=-40.0,
                 delta_mid_ant=4.9)
    assert exaustao(l, 5.0, agressao_antes=400.0) is None

def test_exaustao_alta_com_impulso_previo_de_5_pts():
    l = _leitura(vol_compra=30.0, vol_venda=5.0, ofi_1s=-40.0,
                 delta_mid_ant=5.0)
    assert exaustao(l, 5.0, agressao_antes=400.0) == "alta"

def test_exaustao_baixa_exige_impulso_negativo():
    l = _leitura(vol_venda=30.0, vol_compra=5.0, ofi_1s=40.0,
                 delta_mid_ant=-4.9)
    assert exaustao(l, 5.0, agressao_antes=400.0) is None

def test_exaustao_baixa_com_impulso_negativo():
    l = _leitura(vol_venda=30.0, vol_compra=5.0, ofi_1s=40.0,
                 delta_mid_ant=-5.0)
    assert exaustao(l, 5.0, agressao_antes=400.0) == "baixa"

def test_rastreador_nao_herda_onda_do_lado_oposto():
    """Onda VENDEDORA (2000) que arrefece para 2x1 não é impulso comprador."""
    b = _Base(compra=2.0, venda=1.0, base_compra=0.0, base_venda=2000.0,
              ofi_1s=-5.0)
    assert b.r.exaustao_atual is None, (
        "exaustão de alta disparada com base de venda e nenhum impulso "
        "comprador")

def test_rastreador_nao_herda_onda_compradora_para_o_lado_vendedor():
    """Onda COMPRADORA (2000) que arrefece para 1x2 não é exaustão de baixa."""
    b = _Base(compra=1.0, venda=2.0, base_compra=2000.0, base_venda=0.0,
              ofi_1s=+5.0)
    assert b.r.exaustao_atual is None

def test_rastreador_marca_exaustao_de_alta_com_impulso_comprador():
    b = _Base(compra=30.0, venda=5.0, base_compra=400.0, base_venda=0.0,
              ofi_1s=-40.0, delta_mid_ant=10.0)
    assert b.r.exaustao_atual == "alta"

def test_rastreador_marca_exaustao_de_baixa_com_impulso_vendedor():
    b = _Base(compra=5.0, venda=30.0, base_compra=0.0, base_venda=400.0,
              ofi_1s=+40.0, delta_mid_ant=-10.0)
    assert b.r.exaustao_atual == "baixa"

def test_rastreador_exaustao_exige_impulso_previo():
    b = _Base(compra=30.0, venda=5.0, base_compra=400.0, base_venda=0.0,
              ofi_1s=-40.0, delta_mid_ant=0.0)
    assert b.r.exaustao_atual is None

# ---------------------------------------------------------------- absorcao

def test_absorcao_de_compra_e_vies_baixista():
    l = _leitura(vol_compra=200.0, vol_venda=20.0, q_ask=80.0,
                 q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) == "compra"

def test_absorcao_de_venda_e_vies_altista():
    l = _leitura(vol_venda=200.0, vol_compra=20.0, q_bid=80.0,
                 q_bid_antes=50.0)
    assert absorcao(l, dist_zona=5.0) == "venda"

def test_absorcao_precisa_de_zona():
    l = _leitura(vol_compra=500.0, vol_venda=10.0, q_ask=80.0,
                 q_ask_antes=50.0)
    assert absorcao(l, dist_zona=50.0) is None

def test_absorcao_precisa_de_volume_minimo():
    l = _leitura(vol_compra=AGRESSAO_MIN_ABSORCAO - 1, vol_venda=1.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None

def test_absorcao_exige_preco_parado_ou_contrario():
    l = _leitura(vol_compra=200.0, vol_venda=10.0, preco_fim=170_030.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None

def test_absorcao_exige_recomposicao_da_fila_oposta():
    l = _leitura(vol_compra=200.0, vol_venda=10.0, q_ask=30.0,
                 q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None

def test_absorcao_sem_margem_de_desequilibrio_nao_dispara():
    """151 x 150 é fluxo neutro: não sustenta leitura de defesa passiva."""
    l = _leitura(vol_compra=151.0, vol_venda=150.0, q_ask=80.0,
                 q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None

def test_absorcao_compra_exige_nivel_de_ask_inalterado():
    """Queda de tick troca a fila de preço: comparar volume ali é falso."""
    l = _leitura(vol_compra=200.0, vol_venda=20.0, q_ask=300.0,
                 q_ask_antes=100.0, p_ask=170_002.5, p_ask_antes=170_005.0)
    assert absorcao(l, dist_zona=5.0) is None

def test_absorcao_compra_recusa_ruptura_alta_alem_de_2_ticks():
    l = _leitura(vol_compra=200.0, vol_venda=20.0, preco_fim=170_025.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None

def test_absorcao_compra_recusa_ruptura_baixa_alem_de_2_ticks():
    l = _leitura(vol_compra=200.0, vol_venda=20.0, preco_fim=169_980.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) is None

def test_absorcao_compra_aceita_1_tick_de_alta():
    """Tolerância de 1 tick: bid subiu, ask ainda travado no nível."""
    l = _leitura(vol_compra=200.0, vol_venda=20.0, preco_fim=170_005.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) == "compra"

def test_absorcao_compra_aceita_2_ticks_para_baixo():
    l = _leitura(vol_compra=200.0, vol_venda=20.0, preco_fim=169_990.0,
                 q_ask=80.0, q_ask_antes=50.0)
    assert absorcao(l, dist_zona=5.0) == "compra"

def test_absorcao_compra_aceita_recomposicao_sem_fila_maior():
    """Iceberg: fila visível encolheu, mas houve reposição no mesmo nível."""
    l = _leitura(vol_compra=200.0, vol_venda=20.0, q_ask=45.0,
                 q_ask_antes=100.0, recomposicao_ask=55.0)
    assert absorcao(l, dist_zona=5.0) == "compra"

def test_absorcao_venda_exige_nivel_de_bid_inalterado():
    l = _leitura(vol_venda=200.0, vol_compra=20.0, q_bid=300.0,
                 q_bid_antes=100.0, p_bid=170_000.0, p_bid_antes=169_995.0)
    assert absorcao(l, dist_zona=5.0) is None

def test_rastreador_absorcao_de_compra_com_fila_recarregada():
    b = _Base(compra=200.0, venda=20.0, base_compra=200.0, base_venda=0.0,
              ofi_1s=0.0, mercado={"q_ask": 130})
    assert b.r.absorcao_atual == "compra"

def test_rastreador_absorcao_nao_dispara_com_preco_subindo():
    b = _Base(compra=200.0, venda=20.0, base_compra=200.0, base_venda=0.0,
              ofi_1s=0.0, mercado={"mid": 100_020.0, "q_ask": 130})
    assert b.r.absorcao_atual is None, (
        "fluxo comprador que subiu não é absorção")

def test_rastreador_absorcao_nao_dispara_com_nivel_mudando():
    b = _Base(compra=200.0, venda=20.0, base_compra=200.0, base_venda=0.0,
              ofi_1s=0.0,
              mercado={"p_ask": 100_000.0, "q_ask": 130})
    assert b.r.absorcao_atual is None, (
        "q_ask subiu porque o nível desceu um tick — não é recarga")

# ---------------------------------------------------------------- cooldown

def test_cooldown_suprime_redisplay_no_mesmo_tipo():
    b = _Base(compra=200.0, venda=20.0, base_compra=200.0, base_venda=0.0,
              ofi_1s=0.0, mercado={"q_ask": 130})
    assert b.r.absorcao_atual == "compra"
    b.r._atualiza_detectores()
    assert b.r.absorcao_atual is None, (
        "o mesmo gatilho re-disparou dentro do cooldown")
    assert b.r._last_fire["absorcao"] == b.T0

def test_cooldown_libera_depois_do_intervalo():
    b = _Base(compra=200.0, venda=20.0, base_compra=200.0, base_venda=0.0,
              ofi_1s=0.0, mercado={"q_ask": 130})
    b.r._last_fire["absorcao"] = b.T0 - 5.0
    b.r._atualiza_detectores()
    assert b.r.absorcao_atual == "compra"

def test_cooldown_e_por_tipo_de_gatilho():
    """Exaustão não pode ser calada pelo cooldown da absorção."""
    b = _Base(compra=30.0, venda=5.0, base_compra=400.0, base_venda=0.0,
              ofi_1s=-40.0, delta_mid_ant=10.0)
    assert b.r.exaustao_atual == "alta"
    b.r._last_fire["exaustao"] = b.T0 - 5.0
    b.r._atualiza_detectores()
    assert b.r.exaustao_atual == "alta"

# ---------------------------------------------------------------- duas janelas

def test_base_anterior_usa_faixa_de_2_janelas():
    """A base sai de [t-6, t-3), não de um snapshot da janela."""
    r = RastreadorMicroestrutura(janela_fluxo_s=3.0)
    t = 1_800_000_000.0
    r._ts_ultimo = t
    r._fluxo.append((t - 5.0, 1, 400.0, 100_000.0))
    r._fluxo.append((t - 2.0, 1, 10.0, 100_000.0))
    assert r._volumes() == (10.0, 0.0, 400.0, 0.0)

def test_fluxo_guarda_duas_janelas():
    r = RastreadorMicroestrutura(janela_fluxo_s=3.0)
    t = 1_800_000_000.0
    r._ts_ultimo = t
    r._fluxo.append((t - 7.0, 1, 9.0, 100_000.0))
    r._fluxo.append((t - 1.0, 1, 1.0, 100_000.0))
    r._expira_fluxo()
    assert len(r._fluxo) == 1 and r._fluxo[0][0] == t - 1.0

# ---------------------------------------------------------------- L1 puro

def test_topo_livro_usa_so_o_melhor_nivel():
    """q_bid/q_ask são a fila do topo, não a soma do ladder inteiro."""
    from winbookcore.dominio.lado import Lado
    snap = Snapshot(ts=datetime(2026, 12, 8, 13, 0, tzinfo=timezone.utc),
                    t_recv_ns=0, bid=167_500.0, ask=167_505.0,
                    ladder=((Lado.BID, 167_500, 40), (Lado.BID, 167_495, 90),
                            (Lado.BID, 167_490, 120), (Lado.ASK, 167_505, 55),
                            (Lado.ASK, 167_510, 80)))
    q_bid, q_ask, p_bid, p_ask = RastreadorMicroestrutura._topo_livro(snap)
    assert (p_bid, p_ask) == (167_500.0, 167_505.0)
    assert q_bid == 40.0 and q_ask == 55.0

def test_varredura_mid_anterior_mede_faixa_t_6_a_t_3():
    r = RastreadorMicroestrutura(janela_fluxo_s=3.0)
    t = 1_800_000_000.0
    r._ts_ultimo = t
    r._mids.append((t - 5.0, 100_000.0))   # dentro de [t-6, t-3)
    r._mids.append((t - 4.0, 100_030.0))
    r._mids.append((t - 1.0, 99_990.0))    # janela atual: não entra
    assert r._varredura_mid_anterior() == 30.0

def test_varredura_sem_amostras_e_zero():
    r = RastreadorMicroestrutura(janela_fluxo_s=3.0)
    r._ts_ultimo = 1_800_000_000.0
    assert r._varredura_mid_anterior() == 0.0
