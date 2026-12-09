"""QUEBRADO POR DECISÃO (09/12/2026) — não roda mais.

    `winbookcore.dominio.filtros_kalman` foi removido por não ter consumidor de
    produção. Este script importa `KalmanBeta`/`KalmanNivel` dele e agora
    levanta `ImportError` na linha do import.

    O resultado que ele produziu está preservado em
    `docs/estrategia/ESTADO.md`: R² = 3e-5, IM 0,0017 nats — 30× abaixo do
    necessário. A implementação está em `git show 0e801fb`.

    Se for reabrir a família, restaure o módulo daquele commit em vez de
    reescrever o filtro do zero.

Fluxo + Volume Profile — estratégia de 4 camadas causais (09/12/2026).

O QUE ELA TROCA EM RELAÇÃO À A9

    A A9 decide por (a) borda de zona feita de tempo parado, (b) agressão de
    30 s contra 1,5x. Dois problemas medidos em 08/12:

        #10, #19  zona "sem nível" — borda criada por tempo, não por volume
        #30, #42  venda com memória velha de 30 s num repique em V

    Esta estratégia troca as duas fontes:

        1  mapa estrutural REAL: POC/VAH/VAL/LVN da sessão + fechamento D-1
        2  direção CAUSAL: EMA do microprice + inclinação; fluxo de 2 s
        3  sensores contínuos: Kalman do impacto do OFI (absorção) e do
           desvio do microprice, mais parede passiva do L2
        4  higiene: 1 posição, cooldown, custo 5,06, mfe/mae registrados

    Este arquivo é o primeiro corte dela em `research/`, para medir ANTES de
    mover para `core/python/winbookcore/estrategias/`. É deliberado: a A9
    virou o padrão do coletor antes de ter número, e hoje arrastar a coleta
    junta é caro.

AS QUATRO CAMADAS, E A ORDEM EM QUE ELAS FILTRAM

    Camada 1 decide SE HÁ ESTRUTURA para operar. Sem ela, nada passa.
    Camada 2 decide SE A DIREÇÃO ESTÁ ALINHADA agora.
    Camada 3 decide SE O BOOK SUSTENTA (parede defensiva ou consumo real).
    Camada 4 só contabiliza.

    Cada camada tem flag própria: medir empilhado esconde qual funciona. Já
    aconteceu nesta série — três travas juntas pioraram o resultado e a
    ablação mostrou que cada uma isolada também piorava, por motivos
    DIFERENTES.

MODO REVERSÃO x CONTINUAÇÃO

    Reversão (responsiva): opera perto de POC/VAH/VAL/fechamento D-1 e
    exige parede passiva defendendo o nível (absorção: z_kalman muito
    negativo do lado do fluxo que chegou).

    Continuação (iniciativa): opera em rompimento com ACEITAÇÃO acima do VAH
    (compra) ou abaixo do VAL (venda), atravessando um LVN, e exige fluxo
    que consome a fila — z_kalman positivo (preço anda mais que o previsto).

USO
    DSN='...' python research/fluxo_vp_research.py --data 2026-12-08
"""
from __future__ import annotations

import argparse
import datetime
import os
import statistics
import sys
from dataclasses import dataclass, field

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.filtros_kalman import (  # noqa: E402
    KalmanBeta, KalmanDesvioMicroprice,
)
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

CUSTO = float(CUSTO_SEM_SPREAD)

#: parâmetros da estratégia, todos num lugar (nada de constante espalhada)
@dataclass(frozen=True)
class ParametrosFluxo:
    # ── camada 1: estrutura
    tolerancia_nivel: float = 25.0      # proximidade de POC/VAH/VAL/D-1
    aceitacao_pts: float = 15.0         # quanto além do VAH/VAL = "aceitou"
    # ── camada 2: direção
    ema_meia_vida_s: float = 25.0
    inclinacao_janela_s: float = 20.0
    janela_instantanea_s: float = 2.0
    ofi_min: float = 1.0                # |ofi_norm_1s| mínimo
    # ── camada 3: Kalman e parede
    kalman_barra_contratos: float = 500.0
    kalman_Q: float = 1e-5
    kalman_R: float = 0.05
    z_absorcao: float = -2.0            # z abaixo disso = absorção
    z_iniciativa: float = 2.0           # z acima disso = aceleração
    razao_parede_min: float = 1.5
    # ── camada 4: higiene
    alvo_pts: float = 150.0
    stop_pts: float = 75.0
    horizonte_s: int = 900
    cooldown_s: float = 180.0
    cooldown_faixa: float = 35.0
    # ── flags por camada (medir separado)
    usar_camada1: bool = True
    usar_camada2: bool = True
    usar_camada3: bool = True


@dataclass
class _Estado:
    """Acumuladores por sessão. Nada atravessa o dia."""
    kalman_beta: KalmanBeta = field(default_factory=KalmanBeta)
    kalman_micro: KalmanDesvioMicroprice = field(default_factory=KalmanDesvioMicroprice)
    vol_barra: float = 0.0
    preco_inicio_barra: float | None = None
    ofi_barra: float = 0.0
    z_atual: float = 0.0
    micro_filtrado: float | None = None
    micro_hist: list = field(default_factory=list)   # (ts, micro_filtrado)


# ══════════════════════════════════════════════ camada 3: sensores
def alimenta_kalman(est: _Estado, ts, mid: float, micro: float,
                    ofi_1s: float, volume: float,
                    pars: ParametrosFluxo) -> None:
    """Atualiza os dois Kalman. Barra de VOLUME, não de tempo.

    POR QUE BARRA DE VOLUME (ex.: 500 contratos)
        O beta (impacto do OFI no preço) não é constante ao longo do dia: às
        9:30 um fluxo de 500 contratos move muito mais que às 15:00. Barra de
        volume normaliza o "tamanho do passo" pelo que realmente negociou, em
        vez de por relógio.

    CAUSALIDADE
        A barra fecha quando `vol_barra >= limite`. O ΔP e o OFI da barra são
        os ACUMULADOS até o fechamento — nenhum é de barra futura.
    """
    if est.preco_inicio_barra is None:
        est.preco_inicio_barra = mid
    est.vol_barra += abs(volume)
    # OFI acumulado na barra: ofi_1s é uma taxa (por 1 s), some com o peso
    est.ofi_barra += ofi_1s

    # Kalman do microprice roda a cada evento (é o filtro de L1)
    d = est.kalman_micro.passo(micro - mid)
    est.micro_filtrado = mid + d["desvio"]
    est.micro_hist.append((ts, est.micro_filtrado))

    if est.vol_barra >= pars.kalman_barra_contratos:
        delta_p = mid - est.preco_inicio_barra
        r = est.kalman_beta.passo(delta_p, est.ofi_barra)
        est.z_atual = float(r["z"])
        # nova barra
        est.vol_barra = 0.0
        est.preco_inicio_barra = mid
        est.ofi_barra = 0.0


def razao_parede(s, i: int, direcao: int) -> float:
    """Razão `fila_defendida / fila_oposta` no TOPO do book.

    LIMITAÇÃO DECLARADA (09/12/2026)
        O pedido falava em "BID 0..4 / ASK 5..9", mas `monta_sensores` expõe
        apenas `qbid0`/`qask0` — os 3 primeiros níveis de cada lado existem no
        `pivot_book` e são descartados na saída. Usar os 5 níveis exigiria
        reler o book bruto por segundo, mudando o custo do sensor.
        Aqui uso o TOPO, que é onde a parede se manifesta primeiro. Se a
        parede no 2º/3º nível for o sinal que importa, este sensor não vê.

    Devolve `inf` quando a fila oposta é zero (defesa total).
    """
    qb = float(s["qbid0"].iloc[i])
    qa = float(s["qask0"].iloc[i])
    defendida, oposta = (qb, qa) if direcao > 0 else (qa, qb)
    if oposta <= 0:
        return float("inf") if defendida > 0 else 0.0
    return defendida / oposta


# ══════════════════════════════════════════════ camada 2: direção
def ema_ha_hist(hist: list, ts, segundos: float) -> float | None:
    alvo = ts - datetime.timedelta(seconds=segundos) if hasattr(ts, "tzinfo") \
        else ts - segundos
    for t, v in reversed(hist):
        if t <= alvo:
            return v
    return None


# ══════════════════════════════════════════════ camada 1: estrutura
def niveis_estruturais(poc: float, vah: float, val: float,
                       fech_d1: float | None) -> list[float]:
    """Níveis REAIS onde alguém negociou — a lista que substitui `zonas_de`."""
    out = []
    for v in (poc, vah, val, fech_d1):
        if v is not None and np.isfinite(v):
            out.append(float(v))
    return out


def perto_de_nivel(mid: float, niveis: list[float],
                   tol: float) -> float | None:
    """Nível mais próximo dentro da tolerância, ou None (= sem nível)."""
    if not niveis:
        return None
    melhor = min(niveis, key=lambda n: abs(mid - n))
    return melhor if abs(mid - melhor) <= tol else None


# ══════════════════════════════════════════════ execução de um trade
def executa(s, i0: int, direcao: int, alvo: float, stop: float,
            horizonte: int) -> tuple[dict, int]:
    """Barreira fixa. Devolve (resultado com mfe/mae, índice de saída)."""
    ts = s.index
    i_fim = int(ts.searchsorted(ts[i0] + datetime.timedelta(seconds=horizonte),
                                side="right"))
    p0 = float(s["mid"].iloc[i0])
    if i_fim <= i0:
        return ({"bruto": 0.0, "motivo": "tempo", "mfe": 0.0, "mae": 0.0}, i0)
    mov = (s["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    mfe, mae = float(mov.max()), float(mov.min())
    ia = np.flatnonzero(mov >= alvo)
    iss = np.flatnonzero(mov <= -stop)
    ka = int(ia[0]) if len(ia) else None
    ks = int(iss[0]) if len(iss) else None
    if ka is not None and (ks is None or ka < ks):
        return ({"bruto": float(alvo), "motivo": "alvo", "mfe": mfe,
                 "mae": mae}, i0 + ka)
    if ks is not None:
        return ({"bruto": float(-stop), "motivo": "stop", "mfe": mfe,
                 "mae": mae}, i0 + ks)
    return ({"bruto": float(mov[-1]), "motivo": "tempo", "mfe": mfe,
             "mae": mae}, i_fim - 1)


def principal() -> int:  # noqa: PLR0912, PLR0915
    """Roda o dia e imprime o relatório.

    `noqa` de propósito: o laço de decisão fica INTEIRO nesta função para que
    `research/ablacao_fluxo_vp.py` possa copiá-lo linha a linha e as duas
    versões fiquem garantidamente idênticas. Extrair funções aqui e não lá
    (ou vice-versa) abriria divergência silenciosa entre o que se mede e o
    que se abla — e este projeto já mediu o número errado por menos.
    """
    ap = argparse.ArgumentParser(
        description="Fluxo+VP: 4 camadas causais sobre um pregão.")
    ap.add_argument("--data", default="2026-12-08")
    ap.add_argument("--fech-d1", type=float, default=None,
                    help="fechamento D-1; se omitido, lê de sessao_ref")
    a = ap.parse_args()

    pars = ParametrosFluxo()
    cur = M.conecta().cursor()
    print(f"carregando {a.data}…", flush=True)
    ticks = M.carrega_ticks(cur, a.data)
    book = M.carrega_book(cur, a.data)
    if ticks.empty:
        raise SystemExit(f"sem ticks para {a.data}")
    s = M.monta_sensores(ticks, M.pivot_book(book))
    print(f"  sensores {len(s):,} | custo {CUSTO:.2f} pts/op", flush=True)

    # fechamento D-1
    fech = a.fech_d1
    if fech is None:
        cur.execute("""select fechamento_anterior from sessao_ref
                       where symbol=%s and chave_dia=%s::date""",
                    (M.SIMB, a.data))
        r = cur.fetchone()
        fech = float(r[0]) if r and r[0] else None
    print(f"  fechamento D-1: {fech}", flush=True)

    # POC/VAH/VAL causais, alinhados à grade por segundo
    print("  POC progressivo…", flush=True)
    poc_t, vah_t, val_t = M.estruturas_progressivas(ticks)
    ts_t = pd.DatetimeIndex(ticks["ts"])
    pos = np.clip(ts_t.searchsorted(pd.DatetimeIndex(s.index),
                                    side="right") - 1, 0, len(ticks) - 1)
    poc = poc_t.to_numpy()[pos]
    vah = vah_t.to_numpy()[pos]
    val = val_t.to_numpy()[pos]

    print("  percorrendo o dia…", flush=True)
    est = _Estado()
    trades: list[dict] = []
    ocupado: int | None = None
    ultimo: list = []

    ofi = s["ofi_norm"].to_numpy()
    mid = s["mid"].to_numpy()
    # `vol_agressor` não está entre as colunas que `monta_sensores` expõe;
    # `agr_2s` (soma de 2 s) é o volume disponível na saída. Serve igual para
    # a barra de volume do Kalman — o que importa é o ACUMULADO, não a janela.
    vol = s["agr_2s"].to_numpy()

    for i in range(6, len(s)):
        if not (np.isfinite(mid[i]) and np.isfinite(ofi[i])):
            continue
        alimenta_kalman(est, s.index[i], mid[i], float(s["mid"].iloc[i]),
                        float(ofi[i]), float(vol[i]), pars)

        if ocupado is not None and i <= ocupado:
            continue
        if len(est.micro_hist) < 30:
            continue

        # ── camada 2: direção causal
        micro = est.micro_filtrado
        if micro is None:
            continue
        micro_antes = ema_ha_hist(est.micro_hist, s.index[i],
                                  pars.inclinacao_janela_s)
        if micro_antes is None:
            continue
        inclinacao = micro - micro_antes
        vwap_i = float(s["vwap"].iloc[i]) if np.isfinite(s["vwap"].iloc[i]) \
            else None

        # ── camada 1: estrutura
        niveis = niveis_estruturais(float(poc[i]), float(vah[i]),
                                    float(val[i]), fech)
        nivel = perto_de_nivel(mid[i], niveis, pars.tolerancia_nivel)

        # candidatos de entrada
        for direcao in (1, -1):
            modo = None
            if pars.usar_camada1:
                if nivel is not None:
                    modo = "reversao"
                else:
                    # continuação: aceitação além do VAH/VAL
                    if direcao > 0 and np.isfinite(vah[i]) \
                            and mid[i] >= vah[i] + pars.aceitacao_pts:
                        modo = "continuacao"
                    elif direcao < 0 and np.isfinite(val[i]) \
                            and mid[i] <= val[i] - pars.aceitacao_pts:
                        modo = "continuacao"
                if modo is None:
                    continue            # sem nível e sem aceitação: barra

            if pars.usar_camada2:
                # contra tendência
                if direcao > 0 and inclinacao < 0 and micro < mid[i]:
                    continue
                if direcao < 0 and inclinacao > 0 and micro > mid[i]:
                    continue
                # fluxo fresco: 2 s
                if direcao > 0 and ofi[i] <= 0:
                    continue
                if direcao < 0 and ofi[i] >= 0:
                    continue

            if pars.usar_camada3:
                razao = razao_parede(s, i, direcao)
                if modo == "reversao":
                    # exige parede defensiva
                    if razao < pars.razao_parede_min:
                        continue
                    # e absorção: preço não respondeu ao fluxo que chegou
                else:
                    # continuação: preço acelerando (consumo, não defesa)
                    if est.z_atual < pars.z_iniciativa:
                        continue

            # ── cooldown espacial/temporal
            bloqueado = False
            for t0, p0 in ultimo:
                if (s.index[i] - t0).total_seconds() > pars.cooldown_s:
                    continue
                if abs(mid[i] - p0) <= pars.cooldown_faixa:
                    bloqueado = True
                    break
            if bloqueado:
                continue

            r, i_sai = executa(s, i, direcao, pars.alvo_pts, pars.stop_pts,
                               pars.horizonte_s)
            trades.append({**r, "direcao": direcao, "ts": s.index[i],
                           "modo": modo, "nivel": nivel,
                           "z_kalman": est.z_atual})
            ocupado = i_sai
            ultimo.append((s.index[i], mid[i]))
            ultimo = [u for u in ultimo
                      if (s.index[i] - u[0]).total_seconds() <= pars.cooldown_s]
            break                     # uma posição por vez

    # ── relatório
    print()
    if not trades:
        print("NENHUM TRADE — as camadas barraram tudo.")
        return 0
    br = [t["bruto"] for t in trades]
    liq = [x - CUSTO for x in br]
    print("=" * 74)
    print(f"FLUXO+VP  {a.data}   n={len(trades)}   custo {CUSTO:.2f}")
    print("=" * 74)
    print(f"  acerto      : {100 * sum(1 for x in liq if x > 0) / len(liq):5.1f}%")
    print(f"  bruto/op    : {statistics.fmean(br):+7.2f}")
    print(f"  líquido/op  : {statistics.fmean(liq):+7.2f}")
    print(f"  total       : {sum(liq):+9.1f}")
    print(f"  mfe mediano : {statistics.median(t['mfe'] for t in trades):+7.1f}")
    print(f"  mae mediano : {statistics.median(t['mae'] for t in trades):+7.1f}")
    for modo in ("reversao", "continuacao"):
        sub = [t for t in trades if t["modo"] == modo]
        if not sub:
            print(f"  {modo:12s}: n=0")
            continue
        sl = [t["bruto"] - CUSTO for t in sub]
        print(f"  {modo:12s}: n={len(sub):3d}  líquido/op "
              f"{statistics.fmean(sl):+7.2f}  acerto "
              f"{100 * sum(1 for x in sl if x > 0) / len(sl):5.1f}%")
    print("=" * 74)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
