"""Fluxo Estrutural — candidata unificada sob custo BTG+RLP (09/12/2026).

O QUE ESTA ESTRATÉGIA JUNTA

    Quatro filtros causais, na ordem pedida:

    1  Ancoragem estrutural  preço a <= 25 pts de POC/VAH/VAL/D-1
    2  Direcional causal     EMA do microprice + OFI instantâneo alinhados
    3  Microestrutura        Estado 8 (LONG) / 0 (SHORT) do book L1
                             + reposição passiva real (queue-reactive)
                             + exaustão com defesa de fila (gatilho B)
    4  Execução              entrada passiva 5 s, custo 2,56, stop 25,
                             alvo estrutural (POC/VWAP) com piso 40 e teto 120

    E `mfe`/`mae` em 100% dos trades, para comparar saída fixa vs alvo no
    POC sem re-rodar.

O QUE A EVIDÊNCIA JÁ DIZ — E POR QUE ISSO MUDA A LEITURA

    Os dois sensores que "sobreviveram" não sobreviveram igual:

      Estado 8/0 do book L1   +1,10 bruto OOS em 09/12 (n=46.001)
                              MAS: quando o experimento de queue-reactive
                              usou IC NÃO-SOBREPOSTO (o certo: snapshots a
                              10 Hz não são independentes), a melhor célula
                              deu -0,10 líquido e o IC cruzou zero.

      Queue-reactive "repõe"  achado ESTRUTURAL validado (lado favorecido
                              repõe ~110/s, oposto foge ~97/s nos dois
                              dias). Não é edge de RETORNO — é descrição de
                              mecânica. Usá-lo como filtro é hipótese, não
                              resultado.

    Então esta estratégia é uma HIPÓTESE nova, e o código trata assim: o
    controle pareado roda junto, e o relatório separa LONG/SHORT e
    09:00-11:00 / 11:00-13:15 justamente para que a alta de +610 pts de
    09/12 não seja confundida com edge.

CUSTO

    Passivo: 2,56 (emol + registro; corretagem zero BTG/RLP).
    A mercado: 7,56 (2,56 + 5,00 de spread medido).
    NÃO é o `CUSTO` de `parametros.py` (10,06), que embute corretagem de
    2,50 de uma nota de OUT/2026 de outra série. Aqui o número é passado
    explicitamente, com o motivo.

CAUSALIDADE
    POC/VAH/VAL vêm de `estruturas_progressivas` (histograma acumulado tick
    a tick). EMA do microprice usa só o passado. A reposição passiva compara
    snapshots consecutivos. O alvo estrutural usa o nível VIGENTE no instante
    do sinal. Nada olha adiante.

USO
    DSN='...' python research/fluxo_estrutural.py --data 2026-12-08
"""
from __future__ import annotations

import argparse
import datetime
import os
import statistics
import sys
from dataclasses import dataclass

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402

#: custos do cenário BTG+RLP (ver docstring do módulo)
# CUSTO — FONTE ÚNICA, IMPORTADA DO CORE (corrigido em 09/12/2026)
#
#   Antes: `C_PASSIVO = 2.56`, que é *apenas* EMOL_PTS. Faltava a corretagem
#   (CORRETAGEM_PTS = 2.50). Toda a série desta sessão subestimou o custo em
#   2,5 pts por trade — o que inflou todo líquido reportado.
#
#   A conta correta do fill passivo (entrada no bid/ask, saída no mid):
#       spread pago : meio spread na entrada (o preço de entrada já é o
#                     bid/ask, não o mid)
#       taxas       : EMOL 2,56 + CORRETAGEM 2,50 = 5,06
#     => CUSTO_SEM_SPREAD = 5,06, que é o que o core já publica e o que
#        `research/fill_passivo_book.py:79` já usava.
#
#   O erro sobreviveu porque cada arquivo definia a sua constante local.
#   Agora importa do core: uma fonte só (dominio/parametros.py).
from winbookcore.dominio.parametros import (  # noqa: E402
    CUSTO as C_MERCADO,
    CUSTO_SEM_SPREAD as C_PASSIVO,
)

#: bordas de imbalance congeladas de 08/12 (do experimento de Markov)
BORDAS_IMB = (0.239, 0.418, 0.583, 0.755)


@dataclass(frozen=True)
class Parametros:
    """Todos os limiares num lugar. Calibrados em 08/12 ou do pedido."""
    #: DISTÂNCIA MÁXIMA AO NÍVEL (09/12/2026 — achado visual).
    #: Era 25: os trades #9 (15 pts), #13 (5) e #14 (25) passavam e todos
    #: foram stop. A 25 pts o preço já não está "no nível" — está a caminho
    #: dele. 15 é o que separa "tocando suporte" de "perto do suporte".
    tolerancia_nivel: float = 15.0
    #: POC/VAH/VAL só valem com 30 min de sessão; antes disso são ruído.
    min_hist_vp_min: int = 30
    #: PAREDE PASSIVA (item 2 do pedido). Soma dos 3 primeiros níveis do
    #: lado defendido >= 2x a soma dos 3 opostos. Medido nos trades ruins:
    #: #9 razão 0,88 | #13 0,89 | #14 1,08 — nenhum tinha parede.
    razao_parede: float = 2.0
    #: ANTÍTESE DO #9 (topo de agressão): proíbe comprar com 1s de compra
    #: muito maior que venda. No #9 foi 99 compra / 518 venda — mas o erro
    #: oposto (comprar em cima de 3x de compra esticada) é o que o pedido
    #: veta. Ratio de agressão 1s acima disso = topo de impulso.
    max_ratio_agressao_1s: float = 3.0
    #: ABSORÇÃO: fluxo vendedor nos 5s tem de ser presente E não romper o
    #: bid. Exige venda_5s > este múltiplo da compra_5s para haver o que
    #: absorver (senão não é absorção, é fluxo neutro).
    min_ratio_absorcao_5s: float = 1.2
    aceitacao_pts: float = 15.0
    ema_meia_vida_s: float = 20.0
    inclinacao_janela_s: float = 20.0
    ofi_min: float = 1.0
    janela_execucao_s: float = 5.0
    janela_reposicao_s: float = 30.0
    stop_pts: float = 25.0
    alvo_piso: float = 40.0
    alvo_teto: float = 120.0
    cooldown_s: float = 180.0
    cooldown_faixa: float = 35.0
    warmup_min: int = 30
    #: flags para medir cada filtro isolado (ablacao)
    usar_estrutura: bool = True
    usar_direcional: bool = True
    usar_estado: bool = True
    usar_reposicao: bool = True
    #: os três filtros novos do pedido de 09/12 (achado visual #9/#13/#14)
    usar_parede: bool = True
    usar_absorcao: bool = True


# ══════════════════════════════════════════ carregamento
def carrega(cur, dia: str):
    ticks = M.carrega_ticks(cur, dia)
    book = M.carrega_book(cur, dia)
    pivot = M.pivot_book(book)
    s = M.monta_sensores(ticks, pivot)
    return ticks, s


def gaps_de(s) -> list:
    dt = s.index.to_series().diff().dt.total_seconds()
    out = []
    for i in np.flatnonzero(dt.to_numpy() > 3.0):
        ini = s.index[i - 1] if i else s.index[i]
        out.append((ini, s.index[i] + datetime.timedelta(seconds=10)))
    return out


def cruza_gap(gaps, t0, dur_s) -> bool:
    t1 = t0 + datetime.timedelta(seconds=dur_s)
    return any(not (t1 < a or t0 > b) for a, b in gaps)


# ══════════════════════════════════════════ filtros
def estrutura(s, i, poc, vah, val, fech, p: Parametros, i_inicio: int = 0):
    """Nível estrutural mais próximo, se dentro da tolerância.

    Devolve o preço do nível, ou None. REGRA DURA (item 1 do pedido):
    `sem nível` -> None imediato. Antes, tolerância de 25 pts deixava passar
    #9 (15 pts), #13 (5) e #14 (25) — todos stop. A 15 pts o preço está NO
    nível; a 25 está a caminho dele.

    POC/VAH/VAL só contam com `min_hist_vp_min` de sessão: nos primeiros
    minutos o histograma é uma amostra minúscula e o POC é ruído puro.
    """
    if not np.isfinite(poc[i]):
        return None
    minutos = (s.index[i] - s.index[i_inicio]).total_seconds() / 60.0
    vp_ok = minutos >= p.min_hist_vp_min
    cand = []
    if vp_ok:
        cand = [v for v in (poc[i], vah[i], val[i])
                if v is not None and np.isfinite(v)]
    if fech is not None and np.isfinite(fech):
        cand.append(fech)          # session_close D-1: sempre válido
    if not cand:
        return None
    mid = float(s["mid"].iloc[i])
    perto = min(cand, key=lambda n: abs(mid - n))
    return perto if abs(mid - perto) <= p.tolerancia_nivel else None


def alvo_estrutural(s, i, direcao, poc, vwap, p: Parametros) -> float | None:
    """Distância até POC ou VWAP, clipada em [piso, teto]."""
    mid = float(s["mid"].iloc[i])
    cand = []
    for v in (poc[i], vwap[i]):
        if v is None or not np.isfinite(v):
            continue
        d = (mid - v) if direcao < 0 else (v - mid)
        if d > 0:
            cand.append(d)
    if not cand:
        return None
    return float(np.clip(min(cand), p.alvo_piso, p.alvo_teto))


def reposicao_passiva(s, i, direcao, p: Parametros) -> float:
    """ΔQ da fila do lado DEFENDIDO nos últimos N segundos, sem execução.

    Aproximação: usamos `qbid0`/`qask0` defasados. O termo de execução
    (`+ V_exec`) exigiria cruzar a fita por nível; aqui a variação BRUTA da
    fila já separa reposição (>0) de fuga (<0), que é o que o filtro pede.

    LIMITAÇÃO DECLARADA: sem o termo de execução, uma fila que consumiu e
    repôs o mesmo tanto lê como 0 (neutra), não como positiva.
    """
    j = int(s.index.searchsorted(
        s.index[i] - datetime.timedelta(seconds=p.janela_reposicao_s)))
    if j < 0 or j >= i:
        return 0.0
    col = "qbid0" if direcao > 0 else "qask0"
    return float(s[col].iloc[i]) - float(s[col].iloc[j])


def parede_l2(book: pd.DataFrame, direcao: int) -> pd.Series:
    """Soma dos 3 primeiros níveis de cada lado, indexada por ts.

    MEDIDO (09/12/2026): `monta_sensores` só publica `qbid0`/`qask0` — UM
    nível. O pedido (item 2) é sobre os 3 primeiros níveis, e essa
    informação existe no BOOK CRU (`bid 0..9`, `ask 10..19`), não no pivô.
    Assumir 3 níveis no sensores custou um KeyError 'qbid1'.

    Devolve DataFrame com `def3` e `op3` do PONTO DE VISTA da compra (bid
    defendido); para venda, inverta ao consultar.
    """
    b = book.copy()
    b["n"] = np.where(b["lado"] == 2, b["nivel"], b["nivel"] - 10)
    top = b[b["n"] <= 2]
    bid3 = (top[top["lado"] == 2].groupby("ts")["volume"].sum()
            .reindex(sorted(top["ts"].unique()), fill_value=0.0))
    ask3 = (top[top["lado"] == 1].groupby("ts")["volume"].sum()
            .reindex(sorted(top["ts"].unique()), fill_value=0.0))
    return pd.DataFrame({"bid3": bid3, "ask3": ask3})


def razao_parede(parede: pd.DataFrame, ts, direcao: int) -> float:
    """Razão defendido/oposto na linha `ts` de `parede_l2`."""
    if ts not in parede.index:
        return 0.0
    bid3 = float(parede.at[ts, "bid3"])
    ask3 = float(parede.at[ts, "ask3"])
    def3, op3 = (bid3, ask3) if direcao > 0 else (ask3, bid3)
    return def3 / op3 if op3 > 0 else 0.0


def absorcao_real(s, i, direcao, p: Parametros) -> bool:
    """ITEM 3: absorção de verdade, não compra no topo da agressão.

    COMPRA (o espelho vale para venda):
      a) havia pressão VENDEDORA nos 5s (`venda_5s >= 1,2 * compra_5s`) —
         sem venda para absorver, não é absorção, é fluxo neutro;
      b) o preço NÃO rompeu abaixo da parede: `mid > bid0` (não quebrou o
         nível defendido);
      c) a fila do Bid se mantém/repõe (`qbid0` atual >= 70% do de 5s atrás);
      d) o último segundo NÃO está esticado a favor
         (`compra_1s <= 3 * venda_1s`) — é isso que veta o #9, onde a
         compra de 1s era o próprio topo que a gente não quer perseguir.

    O #9 medido: 1s compra 99 / venda 518. O `mid` não quebrou, mas a
    agressão estava virando para o lado errado no instante da entrada.
    """
    ts = s.index[i]
    j5 = int(s.index.searchsorted(ts - datetime.timedelta(seconds=5)))
    j1 = int(s.index.searchsorted(ts - datetime.timedelta(seconds=1)))
    if j5 >= i or j1 >= i:
        return False

    c5 = float(s["vol_compra"].iloc[j5:i].sum())
    v5 = float(s["vol_venda"].iloc[j5:i].sum())
    c1 = float(s["vol_compra"].iloc[j1:i].sum())
    v1 = float(s["vol_venda"].iloc[j1:i].sum())

    if direcao > 0:
        if v5 <= 0 or v5 < p.min_ratio_absorcao_5s * max(c5, 1.0):
            return False                      # (a) não há venda a absorver
        if float(s["mid"].iloc[i]) < float(s["bid"].iloc[i]):
            return False                      # (b) rompeu a parede
        if float(s["qbid0"].iloc[i]) < 0.7 * float(s["qbid0"].iloc[j5]):
            return False                      # (c) a fila fugiu
        if v1 > 0 and c1 > p.max_ratio_agressao_1s * v1:
            return False                      # (d) topo de agressão (#9)
        return True
    if c5 <= 0 or c5 < p.min_ratio_absorcao_5s * max(v5, 1.0):
        return False
    if float(s["mid"].iloc[i]) > float(s["ask"].iloc[i]):
        return False
    if float(s["qask0"].iloc[i]) < 0.7 * float(s["qask0"].iloc[j5]):
        return False
    if c1 > 0 and v1 > p.max_ratio_agressao_1s * c1:
        return False
    return True


def fill_passivo(s, i, direcao, expira_s) -> tuple[int, float] | None:
    """Enche se o preço tocar o topo nos `expira_s` seguintes.

    Compra: precisa de agressor vendedor (`agr_2s_v` crescendo e `ask` caindo
    até o bid). Como não temos a fita por tick aqui, usamos uma proxy
    conservadora: o `mid` atingir o `bid` do sinal, o que significa que
    alguém atravessou o spread para vender.

    Devolve (i_fill, preco_fill) ou None.
    """
    ts = s.index
    i_fim = int(ts.searchsorted(ts[i] + datetime.timedelta(seconds=expira_s),
                                side="right"))
    if i_fim <= i:
        return None
    bid = float(s["bid"].iloc[i])
    ask = float(s["ask"].iloc[i])
    mid = s["mid"].iloc[i:i_fim].to_numpy()
    if direcao > 0:
        # compra passiva no bid: enche se o mid chegar ao bid (spread cruzado
        # para baixo) — proxy de vendedor agressivo batendo na nossa ordem
        k = np.flatnonzero(mid <= bid + 1e-9)
        if len(k):
            return i + int(k[0]), bid
    else:
        k = np.flatnonzero(mid >= ask - 1e-9)
        if len(k):
            return i + int(k[0]), ask
    return None


def saida(s, i0, direcao, stop, alvo, horizonte, gaps):
    """Barreira: stop 25, alvo estrutural, horizonte. Devolve dict."""
    ts = s.index
    i_fim = int(ts.searchsorted(ts[i0] + datetime.timedelta(seconds=horizonte),
                                side="right"))
    if i_fim <= i0 or cruza_gap(gaps, ts[i0], horizonte):
        return None
    p0 = float(s["mid"].iloc[i0])
    mov = (s["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    mfe, mae = float(mov.max()), float(mov.min())
    ia = np.flatnonzero(mov >= alvo)
    iss = np.flatnonzero(mov <= -stop)
    ka = int(ia[0]) if len(ia) else None
    ks = int(iss[0]) if len(iss) else None
    if ka is not None and (ks is None or ka < ks):
        return {"bruto": float(alvo), "motivo": "alvo", "mfe": mfe,
                "mae": mae, "i_sai": i0 + ka}
    if ks is not None:
        return {"bruto": float(-stop), "motivo": "stop", "mfe": mfe,
                "mae": mae, "i_sai": i0 + ks}
    return {"bruto": float(mov[-1]), "motivo": "tempo", "mfe": mfe,
            "mae": mae, "i_sai": i_fim - 1}


# ══════════════════════════════════════════ motor
def estados(s, bordas=BORDAS_IMB):
    qb = s["qbid0"].to_numpy(dtype=float)
    qa = s["qask0"].to_numpy(dtype=float)
    tot = qb + qa
    imb = np.where(tot > 0, qb / tot, 0.5)
    faixa = np.searchsorted(bordas, imb)
    spread = s["spread"].to_numpy(dtype=float)
    sx = np.where(spread <= 7.5, 0, 1)
    return faixa * 2 + sx


def roda(  # noqa: PLR0912, PLR0915, C901
    s, poc, vah, val, fech, p: Parametros, gaps, bordas=BORDAS_IMB,
    parede: pd.DataFrame | None = None,
):
    """Percorre o dia. Devolve lista de trades."""
    est = estados(s, bordas)
    ofi = s["ofi_norm"].to_numpy()
    mid = s["mid"].to_numpy()
    vwap = s["vwap"].to_numpy()

    # EMA do microprice: microprice ~ mid + delta_microprice
    micro = mid + s["delta_microprice"].to_numpy()
    ema = np.full(len(s), np.nan)
    ts = s.index
    cur = None
    t_ant = None
    for i in range(len(s)):
        if not np.isfinite(micro[i]):
            continue
        if cur is None:
            cur = micro[i]
        else:
            dt = (ts[i] - t_ant).total_seconds() if t_ant else 1.0
            alpha = 1.0 - 0.5 ** (dt / p.ema_meia_vida_s) if dt > 0 else 1.0
            cur = alpha * micro[i] + (1 - alpha) * cur
        ema[i] = cur
        t_ant = ts[i]

    # índice de EMA de N s atrás
    ema_ts = pd.DatetimeIndex(ts)
    alvo_idx = ema_ts.searchsorted(
        ema_ts - pd.Timedelta(seconds=p.inclinacao_janela_s), side="left")
    ema_ant = np.where(alvo_idx < np.arange(len(s)), ema[alvo_idx], np.nan)

    warm = int((ts[0] + pd.Timedelta(minutes=p.warmup_min)).timestamp() * 1e9)
    warm_ns = pd.DatetimeIndex(ts).as_unit("ns").asi8

    trades = []
    ocupado = None
    ultimo: list = []
    #: primeiro índice com sensor válido — referência do "tempo de sessão"
    #: para a regra dos 30 min de histórico de Volume Profile
    i_ini = int(np.flatnonzero(np.isfinite(mid))[0]) if np.any(
        np.isfinite(mid)) else 0

    for i in range(10, len(s) - 2):
        if warm_ns[i] < warm:
            continue
        if ocupado is not None and i <= ocupado:
            continue
        if not (np.isfinite(mid[i]) and np.isfinite(ofi[i])
                and np.isfinite(ema[i]) and np.isfinite(ema_ant[i])):
            continue

        # 1) ancoragem estrutural DURA (<=15 pts, sem "sem nível")
        nivel = estrutura(s, i, poc, vah, val, fech, p, i_inicio=i_ini)
        if p.usar_estrutura and nivel is None:
            continue

        incl = ema[i] - ema_ant[i]

        for d in (1, -1):
            # 3) estado do book
            if p.usar_estado:
                exigido = 8 if d > 0 else 0
                if est[i] != exigido:
                    continue

            # 2) direcional causal (anti-drift / anti-repique)
            if p.usar_direcional:
                if d > 0 and not (incl > 0 and ofi[i] > p.ofi_min):
                    continue
                if d < 0 and not (incl < 0 and ofi[i] < -p.ofi_min):
                    continue

            # 3b) reposição passiva real
            if p.usar_reposicao:
                if reposicao_passiva(s, i, d, p) <= 0:
                    continue

            # 3c) PAREDE PASSIVA L2 (item 2) — 3 níveis defendidos vs 3 opostos
            if p.usar_parede:
                if parede is None or \
                        razao_parede(parede, ts[i], d) < p.razao_parede:
                    continue

            # 3d) ABSORÇÃO REAL (item 3) — não comprar em topo de agressão
            if p.usar_absorcao and not absorcao_real(s, i, d, p):
                continue

            # 4) alvo estrutural + higiene
            alvo = alvo_estrutural(s, i, d, poc, vwap, p)
            if alvo is None:
                continue
            bloq = False
            for t0, p0 in ultimo:
                if (ts[i] - t0).total_seconds() > p.cooldown_s:
                    continue
                if abs(mid[i] - p0) <= p.cooldown_faixa:
                    bloq = True
                    break
            if bloq:
                continue

            # entrada passiva
            f = fill_passivo(s, i, d, p.janela_execucao_s)
            if f is None:
                continue
            i_fill, preco_fill = f
            r = saida(s, i_fill, d, p.stop_pts, alvo, 900, gaps)
            if r is None:
                continue

            trades.append({**r, "direcao": d, "ts_sinal": ts[i],
                           "ts_fill": ts[i_fill], "preco_fill": preco_fill,
                           "nivel": nivel, "alvo": alvo,
                           "estado": int(est[i])})
            ocupado = r["i_sai"]
            ultimo.append((ts[i], mid[i]))
            ultimo = [u for u in ultimo
                      if (ts[i] - u[0]).total_seconds() <= p.cooldown_s]
            break
    return trades


# ══════════════════════════════════════════ relatorio
def resumo(tr, custo):
    if not tr:
        return None
    br = [t["bruto"] for t in tr]
    liq = [x - custo for x in br]
    return {
        "n": len(br),
        "bruto": statistics.fmean(br),
        "liq": statistics.fmean(liq),
        "total": sum(liq),
        "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq),
        "mfe": statistics.median(t["mfe"] for t in tr),
        "mae": statistics.median(t["mae"] for t in tr),
    }


def linha(rot, m):
    if m is None:
        print(f"  {rot:34s} n=0")
        return
    print(f"  {rot:34s} n={m['n']:4d}  acerto {m['acerto']:5.1f}%  "
          f"bruto {m['bruto']:+7.2f}  liq {m['liq']:+7.2f}  "
          f"total {m['total']:+8.1f}  mfe {m['mfe']:+6.1f}  mae {m['mae']:+6.1f}")


def principal() -> int:  # noqa: PLR0915
    ap = argparse.ArgumentParser(description="Fluxo Estrutural — 4 filtros.")
    ap.add_argument("--data", required=True)
    ap.add_argument("--fech-d1", type=float, default=168100.0)
    a = ap.parse_args()

    p = Parametros()
    cur = M.conecta().cursor()
    print(f"carregando {a.data}…", flush=True)
    ticks, s = carrega(cur, a.data)
    if s.empty:
        raise SystemExit(f"sem dados para {a.data}")
    gaps = gaps_de(s)
    print(f"  sensores {len(s):,} | gaps {len(gaps)} | "
          f"custo passivo {C_PASSIVO} / mercado {C_MERCADO}", flush=True)

    pt, vt, lt = M.estruturas_progressivas(ticks)
    ts_t = pd.DatetimeIndex(ticks["ts"])
    pos = np.clip(ts_t.searchsorted(pd.DatetimeIndex(s.index), side="right") - 1,
                  0, len(ticks) - 1)
    poc, vah, val = pt.to_numpy()[pos], vt.to_numpy()[pos], lt.to_numpy()[pos]

    print("  rodando…", flush=True)
    tr = roda(s, poc, vah, val, a.fech_d1, p, gaps)

    print()
    print("=" * 96)
    print(f"FLUXO ESTRUTURAL — {a.data}")
    print("=" * 96)
    linha("TODOS (passivo 2,56)", resumo(tr, C_PASSIVO))
    linha("LONG", resumo([t for t in tr if t["direcao"] > 0], C_PASSIVO))
    linha("SHORT", resumo([t for t in tr if t["direcao"] < 0], C_PASSIVO))
    linha("TODOS (mercado 7,56)", resumo(tr, C_MERCADO))

    if tr:
        por_hora: dict = {}
        for t in tr:
            por_hora.setdefault(t["ts_sinal"].hour, []).append(t)
        print()
        print("  por hora (passivo):")
        for h in sorted(por_hora):
            m = resumo(por_hora[h], C_PASSIVO)
            print(f"    {h:02d}h  n={m['n']:3d}  liq {m['liq']:+7.2f}  "
                  f"total {m['total']:+8.1f}")

        print()
        print("  motivos de saída: alvo/stop/tempo")
        from collections import Counter  # noqa: PLC0415
        c = Counter(t["motivo"] for t in tr)
        for k, v in c.most_common():
            print(f"    {k:6s} {v:3d} ({100 * v / len(tr):.0f}%)")

    # controle de drift: mesma direção, entradas aleatórias
    print()
    print("  CONTROLE PAREADO (entradas aleatórias, mesma geometria):")
    rng = np.random.default_rng(20261209)
    for d, nome in ((1, "LONG"), (-1, "SHORT")):
        sub = [t for t in tr if t["direcao"] == d]
        if not sub:
            continue
        idx = list(range(10, len(s) - 2))
        br = []
        for _ in range(max(50, len(sub))):
            i = int(rng.choice(idx))
            r = saida(s, i, d, p.stop_pts, 60.0, 900, gaps)
            if r is not None:
                br.append(r["bruto"])
        if br:
            print(f"    {nome} aleatório n={len(br):3d}  "
                  f"bruto {statistics.fmean(br):+7.2f}  "
                  f"liq {statistics.fmean(br) - C_PASSIVO:+7.2f}")

    print()
    print("=" * 96)
    print("LEITURA OBRIGATÓRIA: 09/12 subiu +610 pts. Qualquer resultado LONG")
    print("positivo nele precisa bater o controle acima para nao ser drift.")
    print("=" * 96)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())


def estrutura_de_ticks(df_ticks, s):
    """POC/VAH/VAL alinhados ao índice de `s`, a partir de um DataFrame.

    Extraído para o exportador de replay não repetir o alinhamento — e para
    ler `ticks` UMA vez só. Antes, o exportador chamava `FE.carrega` num
    instante e `_consulta` noutro, e com coleta ao vivo os dois discordavam
    em segundos (replay 22 trades vs relatório 20, medido 09/12/2026).
    """
    pt, vt, lt = M.estruturas_progressivas(df_ticks)
    ts_t = pd.DatetimeIndex(df_ticks["ts"])
    pos = np.clip(ts_t.searchsorted(pd.DatetimeIndex(s.index), side="right") - 1,
                  0, len(df_ticks) - 1)
    return pt.to_numpy()[pos], vt.to_numpy()[pos], lt.to_numpy()[pos]
