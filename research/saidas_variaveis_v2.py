"""Saídas variáveis na Exaustão v2 — 08/12 (08/12/2026).

A PERGUNTA

    A grade de escala (`644a3ff`) mostrou que sair do stop de 25 pts muda tudo.
    Mas a melhor célula (V2-Rev 150/75/900, cooldown 600s/80pt: +27,21 líq/op,
    n=86) usa geometria FIXA. Fixo ignora o que o mercado está fazendo: em dia
    de 1.720 pts de amplitude, 150/75 é outra coisa que em dia de 400.

    Três modelos de saída que se ADAPTAM, todos causais, todos com o mesmo
    gatilho V2-Rev e o mesmo cooldown 600s/80pt:

        A  stop = clip(1,5 × ATR15m, 50, 150) · alvo = 2,0 × stop · 900 s
        B  stop no extremo da exaustão (3 min) +15 · alvo até VWAP/POC
           (filtrado: não entra se alvo < 1,8 × stop)
        C  trailing 1,5 × ATR15m a favor do MFE · alvo longo 3,0 × stop · 900 s

    Referência: o fixo 150/75/900.

POR QUE ATR DE 15 MIN E NÃO 5 OU 60

    15 min é a janela que o usuário fixou, e ela casa com o horizonte de 900 s:
    o stop dimensiona-se pela volatilidade do MESMO período em que o trade vai
    viver. ATR de 5 min daria stop apertado dentro do ruído (o erro do 25 pts);
    de 60 min, stop largo demais para um trade de 15 min.

CAUSALIDADE — O PONTO QUE MAIS PODE MATAR ESTE EXPERIMENTO

    `atr_15m[i]` usa SÓ barras de 1 min ANTERIORES a `i`. Nenhuma barra que
    contenha o próprio `i`. A barra corrente está aberta quando o sinal dispara:
    incluir a máxima dela seria saber o futuro por até 60 s.

    Mesma coisa no extremo de 3 min do Modelo B e no POC/VWAP: todos usam
    `s.index[i]` como corte, nunca `i+1`.

    `estruturas_progressivas()` é o POC vivo do motor — histograma acumulado
    tick a tick, sem repintura. É o que B usa.

CUSTO

    5,06 pts/op (`CUSTO_SEM_SPREAD`) — saída compara contra o mid, só metade
    do spread é paga. Mesma régua do A/B e da grade.

O QUE ESTE SCRIPT NÃO FAZ

    Não escolhe o vencedor como "a configuração". Quatro modelos sobre UM dia
    também é receita de sobreajuste. O que decide é a ORDEM entre eles e se a
    diferença sobrevive em 09/12 e dias direcionais.

USO
    DSN='...' python research/saidas_variaveis_v2.py [--data 2026-12-08]
"""
from __future__ import annotations

import argparse
import datetime
import os
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

DIA_PADRAO = "2026-12-08"
CUSTO = float(CUSTO_SEM_SPREAD)

COOLDOWN_S = 600.0
COOLDOWN_FAIXA = 80.0

HORIZONTE_S = 900

#: ATR de 15 min em barras de 1 min. Causal: só barras FECHADAS antes de `i`.
ATR_MIN = 15
STOP_MIN, STOP_MAX = 50.0, 150.0
MULT_STOP = 1.5
MULT_ALVO_A = 2.0
MULT_ALVO_C = 3.0
FOLGA_EXTREMO = 15.0
EXTREMO_MIN = 3
PAYOFF_MIN_B = 1.8

#: referência
FIXO = (150.0, 75.0, 900)


# ═══════════════════════════════════════════════════════ ATR causal
def atr_15m(ticks: pd.DataFrame, grade: pd.DatetimeIndex) -> np.ndarray:
    """ATR de 15 barras de 1 min, alinhado ao índice `grade` (por segundo).

    CAUSALIDADE (08/12/2026)
        `barras` são buckets de 1 min do `last`. Para cada instante `t` da
        grade, uso apenas as barras cujo bucket TERMINOU antes de `t`
        (`fim < t`). A barra que contém `t` está aberta e É EXCLUÍDA.

        Sem isso: o ATR do sinal das 10:03:20 incluiria a barra 10:03:00–10:03:59,
        que ainda não aconteceu — look-ahead de até 60 s num stop que decide o
        resultado do trade.

    ATR = média de (high − low) das últimas 15 barras fechadas. True Range
    clássico incluiria o fechamento anterior; aqui uso high−low puro porque a
    barra é de 1 min e o gap entre barras do WIN intradiário é ~0, então a
    diferença é nula e high−low é mais simples de auditar.
    """
    # bucket de 1 min; `fim` = instante em que a barra fecha
    idx = pd.DatetimeIndex(ticks["ts"])
    bucket = idx.floor("min")
    g = ticks.groupby(bucket)["last"]
    alta = g.max().to_numpy()
    baixa = g.min().to_numpy()
    rng = alta - baixa
    # `.unique()` de índice com tz devolve array de Timestamp (dtype object);
    # somar timedelta64 num object estoura. Passar por DatetimeIndex normaliza.
    fim = (pd.DatetimeIndex(bucket.unique()) + pd.Timedelta(seconds=60)).to_numpy()

    # para cada `t` da grade: quantas barras terminaram ANTES de t
    t = grade.to_numpy()
    n_fechadas = np.searchsorted(fim, t, side="right")

    atr = np.full(len(grade), np.nan)
    for k in range(ATR_MIN, len(grade)):
        n = n_fechadas[k]
        if n < ATR_MIN:
            continue
        atr[k] = float(np.mean(rng[n - ATR_MIN:n]))
    return atr


# ═══════════════════════════════════════════════════════ gatilho V2-Rev
def gatilho_rev(s: pd.DataFrame) -> list[dict]:
    """V2-Rev: exaustão de verdade (entra CONTRA a perna que secou).

    `agr_2s_c` seca -> exige `agr_2s_v > agr_2s_c` -> entra SHORT (direcao −1)
    `agr_2s_v` seca -> exige `agr_2s_c > agr_2s_v` -> entra LONG  (direcao +1)

    IDÊNTICO a `escala_horizonte_v2.gatilho(s, "rev")` — inclusive na FILA de
    referência, que é o lado OPOSTO ao que secou:

        secou a compra  ->  fila monitorada é `qask0` (o lado vendedor)
        secou a venda   ->  fila monitorada é `qbid0`

    DIVERGÊNCIA CORRIGIDA (08/12/2026)
        A 1ª versão deste arquivo checava a fila do MESMO lado que secou
        (`qbid0` quando secou compra). Resultou em 3.626 eventos contra os
        1.632 da grade, e n=89 em vez de 86 — a comparação deixaria de ser
        pareada com o benchmark `644a3ff`. O que importa é a fila do lado
        que PODE reagir, ou seja a oposta.
    """
    ev = []
    armado = None
    agr_c = s["agr_2s_c"].to_numpy()
    agr_v = s["agr_2s_v"].to_numpy()
    qask = s["qask0"].to_numpy()
    qbid = s["qbid0"].to_numpy()
    mid = s["mid"].to_numpy()
    idx = s.index

    for i in range(6, len(s)):
        if not np.isfinite(s["z_agressao"].iloc[i]):
            continue
        seca_c = agr_c[i] < M.DESACELERA * agr_c[max(0, i - 5):i].max()
        seca_v = agr_v[i] < M.DESACELERA * agr_v[max(0, i - 5):i].max()
        if armado is None:
            if seca_c:
                armado = (i, "compra")
            elif seca_v:
                armado = (i, "venda")
        if armado is None:
            continue

        i0, secou = armado
        c, v = agr_c[i], agr_v[i]
        # fila do lado OPOSTO ao que secou
        if secou == "compra":
            fila, fila0 = qask[i], qask[i0]
            agride = v > c          # V2-Rev: espera o vendedor dominar
            direcao = -1            # entra short
        else:
            fila, fila0 = qbid[i], qbid[i0]
            agride = c > v
            direcao = 1             # entra long

        if fila > fila0 and agride:
            ev.append({"ts": idx[i], "i": i, "mid": float(mid[i]),
                       "direcao": direcao})
            armado = None
        elif (idx[i] - idx[i0]).total_seconds() > 300:
            armado = None
    return ev


def trava(ev: list[dict]) -> list[dict]:
    """Mesma regra de `M.trava_espacial`, mas com cooldown 600 s / 80 pts.

    Não reuso `M.trava_espacial`: ele lê `COOLDOWN_S`/`COOLDOWN_FAIXA` do
    MÓDULO (180/35) e não aceita parâmetro. Copiar a regra aqui é o certo —
    o motor não pode ser alterado, e mexer nos módulo-globais vazaria para
    outras funções.
    """
    saida, ultimos = [], []
    for e in ev:
        bloqueado = False
        for ts0, px0 in ultimos:
            dt = (e["ts"] - ts0).total_seconds()
            if dt > COOLDOWN_S:
                continue
            if abs(e["mid"] - px0) > M.COOLDOWN_AFROUXA:
                continue
            if abs(e["mid"] - px0) <= COOLDOWN_FAIXA:
                bloqueado = True
                break
        if bloqueado:
            continue
        saida.append(e)
        ultimos.append((e["ts"], e["mid"]))
        ultimos = [u for u in ultimos
                   if (e["ts"] - u[0]).total_seconds() <= COOLDOWN_S]
    return saida


# ═══════════════════════════════════════════════════════ execução
def _janela(s: pd.DataFrame, i0: int, horizonte: int):
    ts = s.index
    fim = ts[i0] + datetime.timedelta(seconds=horizonte)
    i_fim = ts.searchsorted(fim, side="right")
    return i_fim


def executa_fixo(s, i0, direcao, alvo, stop, horizonte) -> dict:
    """Barreira fixa. Mesma lógica de `mede()`."""
    return executa_fixo_i(s, i0, direcao, alvo, stop, horizonte)[0]


def executa_fixo_i(s, i0, direcao, alvo, stop, horizonte) -> tuple[dict, int]:
    """Barreira fixa. Devolve (resultado, índice de saída).

    O índice de saída é o que permite ocupar a posição pelo tempo REAL, não
    pelo horizonte inteiro (bug corrigido em 08/12/2026).
    """
    i_fim = _janela(s, i0, horizonte)
    p0 = float(s["mid"].iloc[i0])
    if i_fim <= i0:
        return ({"bruto": 0.0, "motivo": "tempo", "mfe": 0.0, "mae": 0.0}, i0)
    mov = (s["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    mfe = float(mov.max())
    mae = float(mov.min())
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


def executa_trailing(s, i0, direcao, stop_ini, alvo_longo, dist, horizonte) -> dict:
    """Trailing: stop anda com o MFE, mantendo `dist` do pico favorável."""
    return executa_trailing_i(s, i0, direcao, stop_ini, alvo_longo, dist,
                              horizonte)[0]


def executa_trailing_i(s, i0, direcao, stop_ini, alvo_longo, dist,
                       horizonte) -> tuple[dict, int]:
    """Trailing: stop anda com o MFE, mantendo `dist` do pico favorável.

    REGRA
        pico = max favorável até agora. O stop fica em `pico - dist`.
        Só anda PARA CIMA (nunca recua). Se o preço chegar ao alvo longo,
        fecha por alvo. Se voltar até `pico - dist`, fecha por trailing com o
        ganho que o pico já garantiu.

    CAUSALIDADE
        No instante `j`, o pico é `max(mov[0:j+1])` — inclui `j`. O stop é
        comparado com `mov[j]`. Ambos no MESMO instante: o pico em `j` é o
        pico até `j`, sem futuro.

    `dist` é fixo no valor do sinal (1,5 × ATR). Trailing com ATR atualizando
    a cada segundo mudaria a definição a cada tick e tornaria a série não
    estacionária; o modelo pedido é distância constante do pico.

    Devolve (resultado, índice de saída) — o índice é o que libera a próxima
    entrada pelo tempo REAL (ver o bug de ocupação em `roda_backtest`).
    """
    i_fim = _janela(s, i0, horizonte)
    p0 = float(s["mid"].iloc[i0])
    mov = (s["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    if len(mov) == 0:
        return ({"bruto": 0.0, "motivo": "tempo", "mfe": 0.0, "mae": 0.0}, i0)

    pico = -np.inf
    stop_atual = -stop_ini
    mae = 0.0
    for j in range(len(mov)):
        v = float(mov[j])
        mae = min(mae, v)
        pico = max(pico, v)                      # pico até j, inclusive
        stop_atual = max(stop_atual, pico - dist, -stop_ini)  # nunca recua
        if v <= stop_atual:
            return ({"bruto": stop_atual, "motivo": "stop",
                     "mfe": float(pico), "mae": mae}, i0 + j)
        if v >= alvo_longo:
            return ({"bruto": float(alvo_longo), "motivo": "alvo",
                     "mfe": float(pico), "mae": mae}, i0 + j)
    return ({"bruto": float(mov[-1]), "motivo": "tempo",
             "mfe": float(pico) if np.isfinite(pico) else 0.0,
             "mae": mae}, i_fim - 1)


# ═══════════════════════════════════════════════════════ Modelo B
def extremo_3min(s: pd.DataFrame, i: int, direcao: int) -> float | None:
    """Máxima (short) / mínima (long) dos 3 min ANTES de `i`, causal.

    Para short (direcao −1) o que importa é onde a perna de alta parou: a
    máxima. Para long, a mínima. Uso janela `(t-180s, t]` — inclui `i`, que
    já está formado quando o sinal dispara.
    """
    ts = s.index
    ini = ts[i] - datetime.timedelta(seconds=60 * EXTREMO_MIN)
    a = int(ts.searchsorted(ini, side="left"))
    jan = s["mid"].iloc[a:i + 1]
    if len(jan) == 0:
        return None
    return float(jan.max()) if direcao < 0 else float(jan.min())


def alvo_estrutural(s, i, direcao, poc, vwap) -> float | None:
    """Distância até VWAP ou POC, o mais próximo NA DIREÇÃO do trade.

    Causal: `poc[i]` (estruturas_progressivas) e `vwap[i]` são do instante do
    sinal. Para short (direcao −1), alvo é um nível ABAIXO do preço; para long,
    acima. Nível do lado errado é descartado.
    """
    p = float(s["mid"].iloc[i])
    cand = []
    for v in (float(poc[i]) if np.isfinite(poc[i]) else None,
              float(vwap[i]) if np.isfinite(vwap[i]) else None):
        if v is None:
            continue
        dist = (p - v) if direcao < 0 else (v - p)
        if dist > 0:
            cand.append(dist)
    if not cand:
        return None
    return min(cand)


# ═══════════════════════════════════════════════════════ contabilidade
def roda_backtest(s, ev, poc, vwap, atr) -> dict:
    """Cada modelo com o SEU PRÓPRIO backtest de uma posição por vez.

    POR QUE UM LAÇO POR MODELO (08/12/2026)
        Duas versões anteriores erraram aqui:

        1ª: ocupação até o FIM DO HORIZONTE. 130 eventos → 21 trades. Era
            "1 posição por 15 min", não "1 posição por vez".

        2ª: ocupação pela saída MAIS CURTA entre os modelos. Isso dava ao
            FIXO uma política que ele não tem (fechar em 300 s por causa do
            trailing do C, e aceitar a próxima entrada). Resultado: 89
            entradas para o fixo contra 86 da grade `644a3ff`.

        A comparação honesta é: cada modelo opera SOZINHO na conta, e a
        ocupação dele é a SUA própria saída. É assim que se responde "como o
        FIXO teria operado" contra "como o TRAILING teria operado" a partir
        dos mesmos sinais.

    Todos os modelos partem da MESMA lista `ev` (gatilho + trava espacial),
    então a diferença entre eles é só a regra de saída.
    """
    out: dict = {"fixo": [], "A": [], "B": [], "C": []}
    out["filtrados_b"] = 0

    # ── FIXO: barreira 150/75/900
    out["fixo"] = _roda_um(s, ev, atr, "fixo", poc, vwap)

    # ── A: stop 1,5×ATR clip, alvo 2×stop
    out["A"] = _roda_um(s, ev, atr, "A", poc, vwap)

    # ── B: extremo 3 min + folga, alvo estrutural, filtro de payoff
    trades_b, filtrados = _roda_um(s, ev, atr, "B", poc, vwap, conta_filtro=True)
    out["B"] = trades_b
    out["filtrados_b"] = filtrados

    # ── C: trailing 1,5×ATR do pico
    out["C"] = _roda_um(s, ev, atr, "C", poc, vwap)
    return out


def _roda_um(s, ev, atr, modelo, poc, vwap, conta_filtro=False):
    """Backtest de UM modelo, uma posição por vez, ocupando pela SUA saída."""
    trades = []
    filtrados = 0
    ocupado_ate = None

    for e in ev:
        if ocupado_ate is not None and e["ts"] <= ocupado_ate:
            continue
        i, d = e["i"], e["direcao"]
        a = atr[i]
        if not np.isfinite(a):
            continue

        if modelo == "fixo":
            r, i_saida = executa_fixo_i(s, i, d, *FIXO)

        elif modelo == "A":
            stop_a = float(np.clip(MULT_STOP * a, STOP_MIN, STOP_MAX))
            alvo_a = MULT_ALVO_A * stop_a
            r, i_saida = executa_fixo_i(s, i, d, alvo_a, stop_a, HORIZONTE_S)

        elif modelo == "B":
            ex = extremo_3min(s, i, d)
            if ex is None:
                filtrados += 1
                continue
            p0 = float(s["mid"].iloc[i])
            stop_b = float(np.clip(abs(p0 - ex) + FOLGA_EXTREMO,
                                   STOP_MIN, STOP_MAX))
            alvo_b = alvo_estrutural(s, i, d, poc, vwap)
            if alvo_b is None or alvo_b < PAYOFF_MIN_B * stop_b:
                filtrados += 1
                continue          # filtrado NÃO ocupa a conta
            r, i_saida = executa_fixo_i(s, i, d, alvo_b, stop_b, HORIZONTE_S)

        else:  # "C"
            dist_c = float(np.clip(MULT_STOP * a, STOP_MIN, STOP_MAX))
            alvo_longo_c = MULT_ALVO_C * dist_c
            r, i_saida = executa_trailing_i(s, i, d, dist_c, alvo_longo_c,
                                            dist_c, HORIZONTE_S)

        trades.append(r)
        ocupado_ate = s.index[min(i_saida, len(s) - 1)]

    return (trades, filtrados) if conta_filtro else trades


def _dur(s, i0, r, horizonte) -> int:
    i_fim = _janela(s, i0, horizonte)
    return i_fim


def out_dur(s, i0, i_fim, horizonte) -> "pd.Timestamp":
    return s.index[min(i_fim, len(s) - 1)]

def resumo(trades: list[dict]) -> dict:
    if not trades:
        return {"n": 0}
    br = [t["bruto"] for t in trades]
    ganhos = [x for x in br if x > 0]
    perdas = [x for x in br if x < 0]
    liq = [x - CUSTO for x in br]
    motivos = {}
    for t in trades:
        motivos[t["motivo"]] = motivos.get(t["motivo"], 0) + 1
    return {
        "n": len(trades),
        "acerto": 100.0 * len(ganhos) / len(trades),
        "ganho": statistics.fmean(ganhos) if ganhos else 0.0,
        "perda": statistics.fmean(perdas) if perdas else 0.0,
        "payoff": (statistics.fmean(ganhos) / abs(statistics.fmean(perdas))
                   if ganhos and perdas else float("nan")),
        "bruto": statistics.fmean(br),
        "liq": statistics.fmean(liq),
        "total": sum(liq),
        "alvo": 100.0 * motivos.get("alvo", 0) / len(trades),
        "stop": 100.0 * motivos.get("stop", 0) / len(trades),
        "tempo": 100.0 * motivos.get("tempo", 0) / len(trades),
        "mfe": statistics.median(t["mfe"] for t in trades),
        "mae": statistics.median(t["mae"] for t in trades),
    }


def principal() -> int:
    ap = argparse.ArgumentParser(
        description="Saídas variáveis (ATR / estrutural / trailing) na Exaustão v2.")
    ap.add_argument("--data", default=DIA_PADRAO)
    a = ap.parse_args()
    dia = a.data

    print(f"carregando {dia}…", flush=True)
    cur = M.conecta().cursor()
    ticks = M.carrega_ticks(cur, dia)
    book = M.carrega_book(cur, dia)
    if ticks.empty:
        raise SystemExit(f"sem ticks para {dia}")
    if book.empty or book["lado"].nunique() < 2:
        raise SystemExit("book sem os DOIS lados — ver test_book_mapeamento_lados")

    s = M.monta_sensores(ticks, M.pivot_book(book))
    print(f"  sensores {len(s):,}", flush=True)

    # ATR causal em grade por segundo
    atr = atr_15m(ticks, s.index)
    print(f"  ATR15m: {np.isfinite(atr).sum():,} válidos de {len(atr):,}"
          f" | p10={np.nanpercentile(atr,10):.1f} p50={np.nanmedian(atr):.1f}"
          f" p90={np.nanpercentile(atr,90):.1f} max={np.nanmax(atr):.1f}",
          flush=True)
    # DIAGNÓSTICO DO TETO (08/12/2026)
    #   MULT_STOP=1.5 sobre ATR p50 157 dá 236 pts — acima de STOP_MAX=150.
    #   Se a maioria dos stops bater no teto, o "adaptativo" vira constante.
    bruto_stop = MULT_STOP * atr[np.isfinite(atr)]
    pct_teto = 100.0 * float((bruto_stop >= STOP_MAX).mean())
    pct_piso = 100.0 * float((bruto_stop <= STOP_MIN).mean())
    print(f"  1.5×ATR: p50={np.nanmedian(bruto_stop):.0f} | "
          f"{pct_teto:.1f}% batem no teto {STOP_MAX:.0f} | "
          f"{pct_piso:.1f}% no piso {STOP_MIN:.0f}", flush=True)

    # POC vivo (causal) — `estruturas_progressivas` devolve índice POSICIONAL
    # (RangeIndex sobre as linhas de `ticks`), não timestamp. Alino por posição
    # com `searchsorted` sobre o índice de ticks, que é o que o motor referencia.
    print("  POC progressivo…", flush=True)
    poc_t, _vah_t, _val_t = M.estruturas_progressivas(ticks)
    ts_ticks = pd.DatetimeIndex(ticks["ts"])
    ts_grade = pd.DatetimeIndex(s.index)
    # posição, dentro de `ticks`, do último tick com ts <= ts_grade[k]
    pos = ts_ticks.searchsorted(ts_grade, side="right") - 1
    pos = np.clip(pos, 0, len(ticks) - 1)
    poc = poc_t.to_numpy()[pos]
    vwap = s["vwap"].to_numpy()

    ev = trava(gatilho_rev(s))
    print(f"  eventos V2-Rev pós-cooldown: {len(ev)}", flush=True)

    r = roda_backtest(s, ev, poc, vwap, atr)
    print(f"  filtrados no B por payoff < {PAYOFF_MIN_B}: {r['filtrados_b']}")

    rot = {"fixo": "FIXO 150/75/900", "A": "A  ATR15m 2:1",
           "B": "B  extremo+estrutural", "C": "C  trailing ATR"}
    print()
    print("=" * 108)
    print(f"{'modelo':24s} {'n':>4s} {'acerto':>7s} {'ganho':>7s} {'perda':>7s}"
          f" {'payoff':>7s} {'bruto':>8s} {'liquid':>8s} {'total':>9s}"
          f" {'alvo%':>6s} {'stop%':>6s} {'tempo%':>7s}")
    print("=" * 108)
    for k in ("fixo", "A", "B", "C"):
        m = resumo(r[k])
        if not m["n"]:
            print(f"{rot[k]:24s} {0:>4d}")
            continue
        print(f"{rot[k]:24s} {m['n']:4d} {m['acerto']:6.1f}% {m['ganho']:7.1f}"
              f" {m['perda']:7.1f} {m['payoff']:7.2f} {m['bruto']:+8.2f}"
              f" {m['liq']:+8.2f} {m['total']:+9.1f} {m['alvo']:5.1f}%"
              f" {m['stop']:5.1f}% {m['tempo']:6.1f}%")

    print()
    print("MFE/MAE medianos (pts) — quanto o trade chega a favor/contra:")
    for k in ("fixo", "A", "B", "C"):
        m = resumo(r[k])
        if m["n"]:
            print(f"  {rot[k]:24s} MFE {m['mfe']:+7.1f}   MAE {m['mae']:+7.1f}")

    print()
    print("=" * 108)
    print("LEITURA: 08/12 é dia LATERAL (+50 pts, amplitude 1.720).")
    print("Saída adaptativa tende a brilhar em dia de amplitude — confirmar em")
    print("dia direcional antes de qualquer conclusão. n pequeno em todos.")
    print("=" * 108)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
