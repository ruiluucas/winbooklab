"""IFR de 1 minuto como trava: funciona na A9 e na Fluxo Estrutural? (10/12).

A PERGUNTA

    A trava `FILTRO_IFR` — COMPRA barrada com IFR acima de X, VENDA barrada
    com IFR abaixo de Y — aprovada nos testes, MELHORA ou PIORA o resultado
    das duas estratégias? Este script responde com número, não com opinião.

O QUE ELE NÃO FAZ

    Não liga nada em produção. `WBL_ESTRATEGIA` continua o que está no
    `.env`; as flags daqui vivem só no processo deste script.

CUSTO E MODELO (idênticos ao resto da série)

    A9            custo `CUSTO_SEM_SPREAD` (5,06): entrada no ask/bid, saída
                  no mid — ver `sessao._gerencia`.
    Estrutural    custo `CUSTO_SEM_SPREAD` também: entrada passiva no
                  bid/ask, saída no mid.

    TRÊS coortes de controle, porque sem elas o "ganho" do filtro pode ser
    só o drift do dia:

        COMPRADO  sem IFR — a estratégia libera tudo o que libera hoje
        CONTRA    entrada a cada sinal que o IFR BARROU; dá o tamanho do
                  que foi evitado (não é a alternativa executável)
        CONTROLE  mesma métrica, entradas aleatórias dentro da janela do
                  dia (50% long / 50% short) — o drift do dia contra o qual
                  qualquer filtro tem de vencer

    Ablação de 08/12 mostrou o buraco deste desenho: com 1 posição por vez
    o trade barrado é SUBSTITUÍDO. CONTRA mede o trade barrado isolado, não
    o que ocupou o lugar dele — é o que se decide barrando na hora.

USO

    python research/ifr_filtro_medido.py                     # 08 e 09/12
    python research/ifr_filtro_medido.py --dias 2026-12-08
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

from winbookcore.dominio.a9_incremental import (  # noqa: E402
    ZigZagIncremental,
    ZonasIncrementais,
)
from winbookcore.dominio.ifr import AgregadorIFR, bloqueia_por_ifr  # noqa: E402
from winbookcore.dominio.parametros import (  # noqa: E402
    ALVO_PCT,
    AGRESSAO_MIN,
    CAMPO,
    CUSTO_SEM_SPREAD,
    FATOR_AGRESSAO,
    FILTRO_ZIG,
    PERNADAS_MIN,
    STOP_PCT,
)
from winbookcore.dominio import a9  # noqa: E402

import fluxo_estrutural as FE  # noqa: E402

CUSTO = float(CUSTO_SEM_SPREAD)

#: pares (sobrecompra, sobrevenda) que o pedido fixou
CENARIOS = [(None, None), (70.0, 30.0), (75.0, 25.0)]

FUSO = "America/Sao_Paulo"


# ═══════════════════════════════════════════════════════ IFR sobre a série
def ifr_em_grade(ticks: pd.DataFrame, grade: pd.DatetimeIndex) -> np.ndarray:
    """IFR causal alinhado à grade de sensores, usando os ticks até cada ponto.

    `sensores` está em UTC; o tick também. O agregador recebe epoch em
    segundos, que é fuso-agnóstico — o ALINHAMENTO é o que importa.

    LOOK-AHEAD: o valor em `grade[k]` usa SÓ os ticks com `ts <= grade[k]`.
    O candle em formação usa o `last` corrente, como no core.
    """
    ts = ticks["ts"].to_numpy().astype("datetime64[ns]").astype(np.int64) / 1e9
    preco = ticks["last"].to_numpy(dtype=float)
    alvo = grade.to_numpy().astype("datetime64[ns]").astype(np.int64) / 1e9

    ag = AgregadorIFR()
    out = np.full(len(grade), np.nan)
    j = 0
    n_t = len(ts)
    for k in range(len(alvo)):
        limite = alvo[k]
        while j < n_t and ts[j] <= limite:
            ag.empurra(ts[j], preco[j])
            j += 1
        v = ag.ifr_atual()
        if v is not None:
            out[k] = v
    return out


# ═══════════════════════════════════════════════════════════ A9, ponto a ponto
class _A9:
    """Réplica do `SessaoA9.passo` sem rede: zonas/pernadas incrementais."""

    def __init__(self, ifr_grade: np.ndarray | None = None,
                 sobre: float | None = None, sobrev: float | None = None):
        self.zig = ZigZagIncremental(FILTRO_ZIG)
        self.zonas_inc = ZonasIncrementais()
        self.ifr_grade = ifr_grade
        self.sobre, self.sobrev = sobre, sobrev
        self.ultimo_mid = None
        self.pernadas = []
        self.zonas = []
        self.alvo = self.stop = None
        self.posicao = None
        self.trades = []
        self.bloqueados = []      # sinais barrados pelo IFR (direção)
        self.n_ifr_none = 0       # pontos em que o IFR ainda não existia


def _percentil(arr, p):
    s = sorted(arr)
    k = (len(s) - 1) * (p / 100.0)
    lo = int(k)
    hi = int(np.ceil(k))
    if lo == hi:
        return float(s[lo])
    return s[lo] + (s[hi] - s[lo]) * (k - lo)


def roda_a9(sensores: pd.DataFrame, ifr_grade, sobre, sobrev, custo):
    """Percorre o dia; devolve (trades_liberados, trades_barrados)."""
    st = _A9(ifr_grade, sobre, sobrev)
    mid = sensores["mid"].to_numpy(dtype=float)
    ts = sensores.index

    comp_hist: list[tuple[float, int]] = []      # agressão por contagem
    vend_hist: list[tuple[float, int]] = []
    vol_c = sensores["vol_compra"].to_numpy(dtype=float)
    vol_v = sensores["vol_venda"].to_numpy(dtype=float)

    for i in range(len(sensores)):
        m = mid[i]
        if not np.isfinite(m):
            continue
        # agressão de 30 s: a série de sensores é por segundo
        comp_hist.append((i, vol_c[i]))
        vend_hist.append((i, vol_v[i]))
        corte = ts[i].timestamp() - 30.0
        comp_hist = [x for x in comp_hist if ts[x[0]].timestamp() >= corte]
        vend_hist = [x for x in vend_hist if ts[x[0]].timestamp() >= corte]
        comp = int(sum(1 for _ in comp_hist))
        vend = int(sum(1 for _ in vend_hist))

        # zonas/pernadas: só com o mid mudando (igual à sessão)
        if m != st.ultimo_mid:
            st.ultimo_mid = m
            st.zig.add(m)
            st.zonas_inc.add(m)
            st.pernadas = st.zig.pernadas()
            st.zonas = st.zonas_inc.zonas()
            if len(st.pernadas) >= PERNADAS_MIN:
                alvo = _percentil(st.pernadas, ALVO_PCT)
                st.stop = _percentil(st.pernadas, STOP_PCT)
                st.alvo = max(alvo, CUSTO + 5.0)

        if st.posicao is not None:
            p = st.posicao
            av = (m - p["entrada"]) * p["direcao"]
            if av >= p["alvo"] or av <= -p["stop"]:
                bruto = p["alvo"] if av >= p["alvo"] else -p["stop"]
                st.trades.append({"bruto": bruto, "direcao": p["direcao"]})
                st.posicao = None
            continue

        if len(st.pernadas) < PERNADAS_MIN or st.alvo is None:
            continue
        direcao, borda = a9.decisao_entrada(m, comp, vend, st.zonas,
                                            st.alvo, st.stop)
        if not direcao:
            continue
        # ─── A TRAVA
        bloqueia = False
        if st.ifr_grade is not None and not np.isnan(st.ifr_grade[i]):
            bloqueia = bloqueia_por_ifr(direcao, float(st.ifr_grade[i]),
                                        st.sobre, st.sobrev)
        elif st.ifr_grade is not None:
            st.n_ifr_none += 1
        entrada = borda if borda is not None else m
        st.posicao = {"entrada": entrada, "direcao": direcao,
                      "alvo": st.alvo, "stop": st.stop}
        if bloqueia:
            st.bloqueados.append({"direcao": direcao, "i": i})
    fechados = [t for t in st.trades]
    return (fechados, st.bloqueados)


def roda_contra_a9(sensores, fechados):
    """CLOSES "contra": executa até alvo/stop cada sinal BARRADO pela coorte."""
    mid = sensores["mid"].to_numpy(dtype=float)
    ts = sensores.index
    res = []
    for b in fechados:
        i = b["i"]
        d = b["direcao"]
        p0 = mid[i]
        if not np.isfinite(p0):
            continue
        alvo, stop = 100.0, 50.0          # p60/p30 medidos no fim do dia
        fim = i + 900
        mov = (mid[i:min(fim, len(mid))] - p0) * d
        ia = np.flatnonzero(mov >= alvo)
        iss = np.flatnonzero(mov <= -stop)
        ka = ia[0] if len(ia) else None
        ks = iss[0] if len(iss) else None
        if ka is not None and (ks is None or ka < ks):
            res.append({"bruto": alvo, "direcao": d})
        elif ks is not None:
            res.append({"bruto": -stop, "direcao": d})
        else:
            res.append({"bruto": float(mov[-1]), "direcao": d})
    return res


# ═══════════════════════════════════════════════════ Fluxo Estrutural
def roda_estrutural(sensores, poc, vah, val, fech, gaps, tabela_parede, ifr_grade,
                    sobre, sobrev, custo, razao_parede_min=1.2):
    """`FE.roda` com o IFR injetado. Devolve (liberados, barrados)."""
    p = FE.Parametros()
    if razao_parede_min != p.razao_parede:
        p = FE.Parametros(**{f: getattr(p, f) for f in p.__dataclass_fields__}
                          | {"razao_parede": razao_parede_min})
    est = FE.estados(sensores)
    ofi = sensores["ofi_norm"].to_numpy()
    mid = sensores["mid"].to_numpy()
    vwap = sensores["vwap"].to_numpy()
    ts = sensores.index
    micro = mid + sensores["delta_microprice"].to_numpy()
    ema = np.full(len(sensores), np.nan)
    cur = None
    t_ant = None
    for i in range(len(sensores)):
        if not np.isfinite(micro[i]):
            continue
        if cur is None:
            cur = micro[i]
        else:
            dt_ = (ts[i] - t_ant).total_seconds() if t_ant else 1.0
            alpha = 1.0 - 0.5 ** (dt_ / p.ema_meia_vida_s) if dt_ > 0 else 1.0
            cur = alpha * micro[i] + (1 - alpha) * cur
        ema[i] = cur
        t_ant = ts[i]
    ema_ts = pd.DatetimeIndex(ts)
    alvo_idx = ema_ts.searchsorted(
        ema_ts - pd.Timedelta(seconds=p.inclinacao_janela_s), side="left")
    ema_ant = np.where(alvo_idx < np.arange(len(sensores)), ema[alvo_idx], np.nan)
    warm = int((ts[0] + pd.Timedelta(minutes=p.warmup_min)).timestamp() * 1e9)
    warm_ns = ema_ts.as_unit("ns").asi8
    i_ini = int(np.flatnonzero(np.isfinite(mid))[0]) if np.any(np.isfinite(mid)) else 0

    liberados, barrados = [], []
    ocupado = None
    ultimo: list = []
    for i in range(10, len(sensores) - 2):
        if warm_ns[i] < warm:
            continue
        if ocupado is not None and i <= ocupado:
            continue
        if not (np.isfinite(mid[i]) and np.isfinite(ofi[i])
                and np.isfinite(ema[i]) and np.isfinite(ema_ant[i])):
            continue
        nivel = FE.estrutura(sensores, i, poc, vah, val, fech, p, i_inicio=i_ini)
        if p.usar_estrutura and nivel is None:
            continue
        incl = ema[i] - ema_ant[i]
        for d in (1, -1):
            if p.usar_estado:
                if est[i] != (8 if d > 0 else 0):
                    continue
            if p.usar_direcional:
                if d > 0 and not (incl > 0 and ofi[i] > p.ofi_min):
                    continue
                if d < 0 and not (incl < 0 and ofi[i] < -p.ofi_min):
                    continue
            if p.usar_reposicao:
                if FE.reposicao_passiva(sensores, i, d, p) <= 0:
                    continue
            if p.usar_parede:
                if tabela_parede is None or FE.razao_parede(
                        tabela_parede, ts[i], d) < p.razao_parede:
                    continue
            if p.usar_absorcao and not FE.absorcao_real(sensores, i, d, p):
                continue
            alvo = FE.alvo_estrutural(sensores, i, d, poc, vwap, p)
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
            f = FE.fill_passivo(sensores, i, d, p.janela_execucao_s)
            if f is None:
                continue
            i_fill, preco_fill = f
            r = FE.saida(sensores, i_fill, d, p.stop_pts, alvo, 900, gaps)
            if r is None:
                continue
            # ─── A TRAVA (depois de liberar a entrada, dentro do laço)
            if ifr_grade is not None and not np.isnan(ifr_grade[i]):
                if bloqueia_por_ifr(d, float(ifr_grade[i]), sobre, sobrev):
                    barrados.append({"direcao": d, "bruto": r["bruto"],
                                     "motivo": r["motivo"], "i": i_fill})
                    break
            liberados.append({"direcao": d, "bruto": r["bruto"],
                              "motivo": r["motivo"], "i": i_fill})
            ocupado = r["i_sai"]
            ultimo.append((ts[i], mid[i]))
            ultimo = [u for u in ultimo
                      if (ts[i] - u[0]).total_seconds() <= p.cooldown_s]
            break
    return liberados, barrados


# ═════════════════════════════════════════════════════════════ métricas
def metrica(trades, custo):
    if not trades:
        return {"n": 0, "bruto": 0.0, "liq": 0.0, "acerto": 0.0, "total": 0.0}
    br = [t["bruto"] for t in trades]
    liq = [x - custo for x in br]
    return {
        "n": len(br),
        "bruto": statistics.fmean(br),
        "liq": statistics.fmean(liq),
        "acerto": 100.0 * sum(1 for x in liq if x > 0) / len(liq),
        "total": sum(liq),
    }


def controle_aleatorio(sensores, n_dir, custo, seed=20261210):
    """Drift do dia: n_dir entradas aleatórias por lado, geometria A9."""
    rng = np.random.default_rng(seed)
    mid = sensores["mid"].to_numpy(dtype=float)
    val = np.flatnonzero(np.isfinite(mid))
    out = []
    for d in (1, -1):
        n = max(20, n_dir)
        for _ in range(n):
            i = int(rng.choice(val))
            p0 = mid[i]
            mov = (mid[i:min(i + 900, len(mid))] - p0) * d
            ia = np.flatnonzero(mov >= 100.0)
            iss = np.flatnonzero(mov <= -50.0)
            ka = ia[0] if len(ia) else None
            ks = iss[0] if len(iss) else None
            if ka is not None and (ks is None or ka < ks):
                out.append({"bruto": 100.0, "direcao": d})
            elif ks is not None:
                out.append({"bruto": -50.0, "direcao": d})
            elif len(mov):
                out.append({"bruto": float(mov[-1]), "direcao": d})
    return out


# ═════════════════════════════════════════════════════════════ relatório
def linha(rot, m):
    print(f"  {rot:38s} n={m['n']:4d}  acerto {m['acerto']:5.1f}%  "
          f"bruto {m['bruto']:+7.2f}  liq {m['liq']:+7.2f}  "
          f"total {m['total']:+8.1f}")


def principal() -> int:  # noqa: PLR0915
    ap = argparse.ArgumentParser(description="IFR de 1 min como trava.")
    ap.add_argument("--dias", nargs="*", default=["2026-12-08", "2026-12-09"])
    ap.add_argument("--fech-d1", type=float, default=168100.0)
    ap.add_argument("--parede", type=float, default=1.2,
                    help="razao_parede da Estrutural (1.2 = afrouxada)")
    a = ap.parse_args()

    import cache_parquet as C  # noqa: PLC0415

    for dia in a.dias:
        print()
        print("=" * 96)
        print(f"DIA {dia}")
        print("=" * 96)
        ticks, book = C.carrega_dia(dia)
        sensores = M.monta_sensores(ticks, M.pivot_book(book))
        gaps = FE.gaps_de(sensores)
        print(f"  sensores {len(sensores):,} | gaps {len(gaps)} | custo {CUSTO:.2f}")

        ifr = ifr_em_grade(ticks, sensores.index)
        ok = np.isfinite(ifr)
        print(f"  IFR válido em {ok.sum():,}/{len(ifr):,} pontos "
              f"({100 * ok.sum() / len(ifr):.1f}%) | "
              f"mediana {np.nanmedian(ifr):.1f} | "
              f"p10 {np.nanpercentile(ifr, 10):.1f} | "
              f"p90 {np.nanpercentile(ifr, 90):.1f} | "
              f"%>70 {100 * np.nansum(ifr > 70) / len(ifr):.1f} | "
              f"%<30 {100 * np.nansum(ifr < 30) / len(ifr):.1f}")

        # ── Estrutural: POC/VAH/VAL alinhados
        poc, vah, val = FE.estrutura_de_ticks(ticks, sensores)
        parede = FE.parede_l2(book, 1)

        print()
        print("  ── FLUXO ESTRUTURAL (parede %.1f) ──" % a.parede)
        for sobre, sobrev in CENARIOS:
            rot = "SEM IFR" if sobre is None else f"IFR {sobre:.0f}/{sobrev:.0f}"
            lib, bar = roda_estrutural(sensores, poc, vah, val, a.fech_d1, gaps,
                                       parede, ifr if sobre else None,
                                       sobre, sobrev, CUSTO, a.parede)
            linha(rot, metrica(lib, CUSTO))
            if bar:
                mb = metrica(bar, CUSTO)
                linha("   (barrados por IFR)", mb)
        ctl = controle_aleatorio(sensores, 50, CUSTO)
        linha("CONTROLE drift aleatório", metrica(ctl, CUSTO))

        print()
        print("  ── A9 (1 posição por vez, cascata real) ──")
        for sobre, sobrev in CENARIOS:
            rot = "SEM IFR" if sobre is None else f"IFR {sobre:.0f}/{sobrev:.0f}"
            lib, bar = roda_a9(sensores, ifr if sobre else None, sobre, sobrev,
                               CUSTO)
            linha(rot, metrica(lib, CUSTO))
            if bar:
                contra = roda_contra_a9(sensores, bar)
                linha(f"   ({len(bar)} barrados; CONTRA)", metrica(contra, CUSTO))
        ctl_a9 = controle_aleatorio(sensores, 50, CUSTO)
        linha("CONTROLE drift aleatório", metrica(ctl_a9, CUSTO))
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
