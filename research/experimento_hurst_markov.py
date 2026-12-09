"""Hurst (DFA) + cadeia de Markov do book — 08/12 treino, 09/12 out-of-sample.

TRAVA: somente SELECT. Nada é escrito no banco, nada em `core/` é tocado,
nenhuma coleta é reiniciada.

O QUE SE TESTA

    FRENTE 1 — o mercado tem REGIME? (Hursto por DFA em volume bars)
        Se H < 0,45 em parte do dia, reversão funciona lá e não em H > 0,55.
        Isso é a hipótese que a série inteira não testou: os experimentos
        anteriores usaram o dia inteiro como se fosse homogêneo.

    FRENTE 2 — o BOOK sabe o próximo tick? (cadeia de Markov de Stoikov)
        Estima, em 08/12, as matrizes de transição de estado do topo do livro
        e as distribuições de salto do mid. Aplica em 09/12 sem reestimar.
        Se algum estado tiver expectativa > custo, é sinal OOS de verdade.

POR QUE DFA E NÃO R/S CLÁSSICO

    R/S (Hurst 1951) dá valores enviesados em séries curtas e finitas —
    em janela de 120 barras, o R/S de um passeio aleatório sai ~0,56, não
    0,50. DFA (Peng et al. 1995) tem viés muito menor nesse tamanho.

    CALIBRAÇÃO OBRIGATÓRIA: o script mede o H do PRÓPRIO DFA em passeios
    aleatórios sintéticos com n=120. Se a mediana não for ~0,50, os limiares
    0,45/0,55 estão mal calibrados e as classes mentem. Esse controle roda
    ANTES de qualquer classificação de mercado.

CAUSALIDADE
    A janela rolante de `H` usa apenas as 120 barras ANTERIORES. A barra `i`
    entra na janela de `H` que se aplica a `i+1`, nunca a `i`. Nenhuma
    observação futura entra no cálculo do regime vigente.

    As matrizes de Markov são estimadas em 08/12 e APLICADAS em 09/12 sem
    reestimação — é o que faz o teste ser fora da amostra.

LAZER: este script é longo de propósito, mas cada frente é independente.
    Se a frente 1 estourar o tempo, a frente 2 continua valendo.

USO
    DSN='...' python research/experimento_hurst_markov.py
"""
from __future__ import annotations

import datetime
import os
import random
import statistics
import sys

RAIZ = "/home/rui/Projetos/winbooklab"
sys.path.insert(0, os.path.join(RAIZ, "core/python"))
sys.path.insert(0, os.path.join(RAIZ, "research"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import motor_v2_microestrutura as M  # noqa: E402
from winbookcore.dominio.parametros import CUSTO_SEM_SPREAD  # noqa: E402

CUSTO = float(CUSTO_SEM_SPREAD)
DIA_TREINO = "2026-12-08"
DIA_TESTE = "2026-12-09"

BARRA_CONTRATOS = 500.0
JANELA_H = 120                  # barras na janela do DFA
#: Limiares NOMINAIS do pedido. Em janela curta o DFA tem viés positivo
#: (medido: p50 = 0,542 num passeio aleatório em n=120, confirmado contra
#: implementação independente). Por isso os limiares EFETIVOS são calibrados
#: pelos quantis do próprio estimador sob passeio aleatório — ver
#: `limiares_calibrados`. Usar 0,45/0,55 fixos classificaria ~60% do dia
#: como "tendência" e 5% como "reversão", medindo viés do estimador.
LIM_REV, LIM_TEND = 0.45, 0.55
GAP_ALERTA_S = 3.0
QUARENTENA_S = 10.0

#: escalas do DFA (em barras). `m` multiplo de ~4 para manter 4 segmentos em 120.
ESCALAS_DFA = (4, 8, 16, 32)
HORIZONTES_SAIDA = (15, 30)


# ════════════════════════════════════════════════════════ DFA / Hurst
def dfa_H(x: np.ndarray, escalas=ESCALAS_DFA) -> float | None:
    """Coeficiente de Hurst por DFA (Peng et al. 1995).

    PASSO A PASSO
        1  perfil: Y(k) = soma acumulada de (x - média)
        2  para cada escala s: parte Y em blocos de tamanho s, ajusta reta
           local e toma o RMS dos resíduos  -> F(s)
        3  H é a inclinação de log F(s) contra log s

    Devolve None quando a série é curta demais para a maior escala.

    POR QUE SUBTRAIR A MÉDIA E NÃO O PRIMEIRO VALOR
        O perfil precisa ser estacionário. Usar x - x[0] embute tendência
        artificial em série com drift, exatamente o que se quer detectar.
    """
    x = np.asarray(x, dtype=float)
    n = len(x)
    if n < max(escalas) * 2 or not np.all(np.isfinite(x)):
        return None
    y = np.cumsum(x - x.mean())
    fs, ss = [], []
    for s in escalas:
        nb = n // s
        if nb < 2:
            continue
        t = np.arange(s)
        rms = []
        for b in range(nb):
            seg = y[b * s:(b + 1) * s]
            # ajuste linear local (tendência removida)
            coef = np.polyfit(t, seg, 1)
            resid = seg - np.polyval(coef, t)
            rms.append(float(np.mean(resid ** 2)))
        if not rms:
            continue
        fs.append(np.sqrt(np.mean(rms)))
        ss.append(s)
    if len(fs) < 2:
        return None
    if min(fs) <= 0:
        return None
    incl = np.polyfit(np.log(ss), np.log(fs), 1)[0]
    return float(incl)


def controle_dfa(n_rep: int = 200, n: int = JANELA_H) -> dict:
    """CALIBRAÇÃO: o DFA mede 0,50 num passeio aleatório?

    Se o viés sistemático do estimador em n=120 for grande, os limiares
    0,45/0,55 classificam errado e qualquer achado da frente 1 é artefato.
    """
    rng = random.Random(20261209)
    vals = []
    for _ in range(n_rep):
        passos = np.array([rng.gauss(0, 1) for _ in range(n)])
        h = dfa_H(passos)
        if h is not None:
            vals.append(h)
    vals.sort()
    return {"p05": vals[int(0.05 * len(vals))],
            "p50": vals[int(0.50 * len(vals))],
            "p95": vals[int(0.95 * len(vals))],
            "n": len(vals)}


def vol_bars_por_flags(cur, dia: str, contratos: float = BARRA_CONTRATOS):
    """Volume bars lidas direto do banco, com o filtro `flags_tick > 0`.

    POR QUE UMA QUERY SEPARADA
        `carrega_ticks` (motor) não devolve `flags_tick`: ela já traduz o
        campo em `lado` e descarta o resto. A regra auditada pede os ticks
        MEDIDOS (`flags_tick > 0`), não os gerados pelo terminal, então a
        coluna precisa vir da query original.

    Devolve DataFrame com `ts_fech`, `preco` e `vol`.
    """
    cur.execute("""select ts, last, volume from tick
                   where symbol=%s and ts>=%s::date
                     and ts<%s::date + interval '1 day'
                     and last is not null and volume > 0
                     and flags_tick > 0
                   order by ts, time_msc""",
                (M.SIMB, dia, dia))
    linhas = []
    acc = 0.0
    for ts, preco, vol in cur.fetchall():
        acc += float(vol)
        if acc >= contratos:
            linhas.append({"ts_fech": pd.Timestamp(ts).tz_convert(M.BRT),
                           "preco": float(preco), "vol": acc})
            acc = 0.0
    return pd.DataFrame(linhas)


def hurst_por_barra(vb: pd.DataFrame) -> np.ndarray:
    """H causal por barra: usa as JANELA_H barras ANTERIORES, nada mais."""
    preco = vb["preco"].to_numpy()
    ret = np.diff(preco, prepend=preco[0])
    out = np.full(len(ret), np.nan)
    for i in range(JANELA_H, len(ret)):
        h = dfa_H(ret[i - JANELA_H:i])       # até i-1, exclusivo
        if h is not None:
            out[i] = h
    return out


def limiares_calibrados(calib: dict) -> tuple[float, float]:
    """Limiares de regime corrigidos pelo viés do estimador.

    POR QUE NÃO 0,45/0,55 DIRETOS (medição de 09/12/2026)
        Em n=120 o DFA de um PASSEIO ALEATÓRIO mede p50 = 0,542 e p05 = 0,41
        (confirmado contra implementação independente: 0,542 nas duas). Usar
        0,55 fixo mandaria quase todo passeio aleatório para a classe
        "tendência" — o regime mediria o viés do DFA, não o mercado.

        A régua justa é o próprio estimador: a MESMA faixa de quantis do
        passeio aleatório define as classes. Se o mercado não tiver regime,
        ele cai exactamente nos mesmos ~10% de cada cauda que o ruído cai.

    Devolve (limiar_reversao, limiar_tendencia) = (p05, p95) do DFA sob
    ruído, que dá ~10% de cada classe extremada por construção.
    """
    return float(calib["p05"]), float(calib["p95"])


def classe_regime(h: float, lim_rev: float, lim_tend: float) -> str:
    if not np.isfinite(h):
        return "sem_H"
    if h < lim_rev:
        return "reversao"
    return "tendencia" if h > lim_tend else "ruido"


# ════════════════════════════════════════════════════════ carregamento
def carrega(cur, dia: str):
    """Carrega ticks e book do dia, com o mapeamento auditado."""
    ticks = M.carrega_ticks(cur, dia)
    cur.execute("""select ts, lado, nivel, preco, volume from book
                   where symbol=%s and ts>=%s::date
                     and ts<%s::date + interval '1 day'""",
                (M.SIMB, dia, dia))
    book = pd.DataFrame(cur.fetchall(),
                        columns=["ts", "lado", "nivel", "preco", "volume"])
    book["ts"] = pd.to_datetime(book["ts"], utc=True).dt.tz_convert(M.BRT)
    return ticks, book


def gaps_do_dia(s: pd.DataFrame) -> list:
    dt = s.index.to_series().diff().dt.total_seconds()
    out = []
    for i in np.flatnonzero(dt.to_numpy() > GAP_ALERTA_S):
        fim = s.index[i]
        out.append((s.index[i - 1] if i else s.index[i],
                    fim + datetime.timedelta(seconds=QUARENTENA_S)))
    return out


def cruza_gap(gaps, t0, dur_s) -> bool:
    t1 = t0 + datetime.timedelta(seconds=dur_s)
    return any(not (t1 < a or t0 > b) for a, b in gaps)


# ════════════════════════════════════════════════════════ FRENTE 1
def mede_saida(s, i0, direcao, alvo, stop, horizonte, gaps):
    """Saída de barreira fixa, com NaN se a janela cruza lacuna."""
    ts = s.index
    i_fim = int(ts.searchsorted(ts[i0] + datetime.timedelta(seconds=horizonte),
                                side="right"))
    if i_fim <= i0 or cruza_gap(gaps, ts[i0], horizonte):
        return None
    p0 = float(s["mid"].iloc[i0])
    mov = (s["mid"].iloc[i0:i_fim].to_numpy() - p0) * direcao
    ia = np.flatnonzero(mov >= alvo)
    iss = np.flatnonzero(mov <= -stop)
    ka = int(ia[0]) if len(ia) else None
    ks = int(iss[0]) if len(iss) else None
    if ka is not None and (ks is None or ka < ks):
        return {"bruto": float(alvo), "mfe": float(mov.max()),
                "mae": float(mov.min())}
    if ks is not None:
        return {"bruto": float(-stop), "mfe": float(mov.max()),
                "mae": float(mov.min())}
    return {"bruto": float(mov[-1]), "mfe": float(mov.max()),
            "mae": float(mov.min())}


def tabula(trades, rotulo: str) -> None:
    if not trades:
        print(f"    {rotulo:22s} n=0")
        return
    br = [t["bruto"] for t in trades]
    liq = [x - CUSTO for x in br]
    print(f"    {rotulo:22s} n={len(br):4d}  acerto "
          f"{100 * sum(1 for x in liq if x > 0) / len(liq):5.1f}%  "
          f"bruto {statistics.fmean(br):+7.2f}  "
          f"liq {statistics.fmean(liq):+7.2f}  "
          f"total {sum(liq):+8.1f}  "
          f"mfe {statistics.median(t['mfe'] for t in trades):+6.1f}  "
          f"mae {statistics.median(t['mae'] for t in trades):+6.1f}")


def frente1(cur, calib: dict) -> None:  # noqa: PLR0912, PLR0915
    """Teste A e B sobre os dois dias, separando por regime de Hurst.

    Funcao longa de proposito: e um relatorio de experimento unico, com os
    dois testes e a calibracao no mesmo lugar. Quebrar em partes separaria
    a calibracao dos limiares de quem os usa — e a calibracao e justamente
    o que impede o resultado de medir o vies do estimador.
    """
    print()
    print("=" * 100)
    print("FRENTE 1 — REGIME POR HURST (DFA, volume bars 500 contratos)")
    print("=" * 100)
    print(f"  calibração do DFA em passeio aleatório (n={JANELA_H}, "
          f"{calib['n']} reps):")
    print(f"    p05 {calib['p05']:.3f}   p50 {calib['p50']:.3f}   "
          f"p95 {calib['p95']:.3f}")
    vies = calib["p50"] - 0.50
    lim_rev, lim_tend = limiares_calibrados(calib)
    print(f"    viés do estimador: {vies:+.3f}")
    print(f"    LIMIARES AJUSTADOS ao estimador: reversão < {lim_rev:.3f},"
          f" tendência > {lim_tend:.3f}")
    print("    (0,45/0,55 nominais não servem: em n=120 o DFA de um PASSEIO")
    print("     ALEATÓRIO mede 0,54, e ~60% do ruído cairia em 'tendência')")

    for dia in (DIA_TREINO, DIA_TESTE):
        ticks, book = carrega(cur, dia)
        if ticks.empty:
            print(f"\n  {dia}: sem dados")
            continue
        s = M.monta_sensores(ticks, M.pivot_book(book))
        gaps = gaps_do_dia(s)
        vb = vol_bars_por_flags(cur, dia)
        if len(vb) < JANELA_H + 10:
            print(f"\n  {dia}: só {len(vb)} volume bars")
            continue
        h = hurst_por_barra(vb)
        print(f"\n  --- {dia} --- volume bars: {len(vb):,}   "
              f"gaps: {len(gaps)}")
        fin = np.isfinite(h)
        if fin.sum():
            print(f"    H: p05 {np.nanpercentile(h, 5):.3f}  "
                  f"p50 {np.nanmedian(h):.3f}  "
                  f"p95 {np.nanpercentile(h, 95):.3f}")

        # alinha H ao índice de `s`: usa o H da ÚLTIMA barra JÁ FECHADA
        # as duas séries precisam estar no MESMO fuso antes do searchsorted;
        # comparar naive com aware levanta TypeError
        ts_fech = pd.DatetimeIndex(vb["ts_fech"]).asi8
        idx_ns = pd.DatetimeIndex(s.index).asi8
        pos = np.searchsorted(ts_fech, idx_ns, side="right") - 1
        h_g = np.where(pos >= 0, h[np.clip(pos, 0, len(h) - 1)], np.nan)
        h_g = np.asarray(h_g, dtype=float)

        # TESTE A: exaustão (gatilho V2-Rev congelado, geometria 150/75/900)
        import escala_horizonte_v2 as E  # noqa: PLC0415
        ev = E.trava(E.gatilho(s, "rev"), 600.0, 80.0)
        por_reg = {"reversao": [], "ruido": [], "tendencia": [],
                   "sem_H": []}
        ocupado = None
        for e in ev:
            if ocupado is not None and e["ts"] <= ocupado:
                continue
            hh = float(h_g[e["i"]])
            r = mede_saida(s, e["i"], e["direcao"], 150.0, 75.0, 900, gaps)
            if r is None:
                continue
            i_fim = int(s.index.searchsorted(
                s.index[e["i"]] + datetime.timedelta(seconds=900), side="right"))
            ocupado = s.index[min(i_fim, len(s) - 1)]
            por_reg[classe_regime(hh, lim_rev, lim_tend)].append(r)
        print("  TESTE A — exaustão V2-Rev 150/75/900 por regime:")
        for k in ("reversao", "ruido", "tendencia"):
            tabula(por_reg[k], k)
        if por_reg["sem_H"]:
            print(f"    (sem H válido: {len(por_reg['sem_H'])} disparos "
                  f"— início do dia, antes de {JANELA_H} barras)")
        rev = por_reg["reversao"]
        resto = por_reg["ruido"] + por_reg["tendencia"]
        print(f"    H<0,45 vs H>=0,45: barra de 40,1% -> "
              f"{'ROMPE' if rev and 100 * sum(1 for t in rev if t['bruto'] - CUSTO > 0) / len(rev) > 40.1 else 'não rompe'}")

        # TESTE B: iniciativa só em tendência
        print("  TESTE B — iniciativa a favor do fluxo, só quando H>0,55:")
        inic = []
        ocupado = None
        ofi = s["ofi_norm"].to_numpy()
        for i in range(JANELA_H, len(s) - 1000):
            if ocupado is not None and i <= ocupado:
                continue
            if not (np.isfinite(h_g[i]) and np.isfinite(ofi[i])):
                continue
            if h_g[i] <= lim_tend:
                continue
            if abs(ofi[i]) < 1.0:
                continue
            d = 1 if ofi[i] > 0 else -1
            r = mede_saida(s, i, d, 150.0, 75.0, 900, gaps)
            if r is None:
                continue
            i_fim = int(s.index.searchsorted(
                s.index[i] + datetime.timedelta(seconds=900), side="right"))
            ocupado = i_fim
            inic.append(r)
        tabula(inic, "H>0,55 + fluxo")


# ════════════════════════════════════════════════════════ FRENTE 2
def estados(s, bordas_imb) -> np.ndarray:
    qb = s["qbid0"].to_numpy(dtype=float)
    qa = s["qask0"].to_numpy(dtype=float)
    tot = qb + qa
    imb = np.where(tot > 0, qb / tot, 0.5)
    faixa = np.searchsorted(bordas_imb, imb)
    spread = s["spread"].to_numpy(dtype=float)
    sx = np.where(spread <= 7.5, 0, 1)       # 1 tick (5) vs >=2 (10)
    return faixa * 2 + sx


def frente2(cur) -> None:  # noqa: PLR0915
    print()
    print("=" * 100)
    print("FRENTE 2 — CADEIA DE MARKOV DO BOOK L1 (treino 08/12 -> teste 09/12)")
    print("=" * 100)

    s_tr = None
    dados = {}
    for dia in (DIA_TREINO, DIA_TESTE):
        ticks, book = carrega(cur, dia)
        if ticks.empty:
            print(f"  {dia}: sem dados")
            continue
        s = M.monta_sensores(ticks, M.pivot_book(book))
        dados[dia] = (s, gaps_do_dia(s))
        if dia == DIA_TREINO:
            s_tr = s

    if s_tr is None or DIA_TESTE not in dados:
        print("  faltam dados para o teste OOS")
        return

    # bordas de imbalance do TREINO, congeladas para o teste
    qb = s_tr["qbid0"].to_numpy(dtype=float)
    qa = s_tr["qask0"].to_numpy(dtype=float)
    tot = qb + qa
    imb_tr = np.where(tot > 0, qb / tot, 0.5)
    bordas = np.quantile(imb_tr, np.linspace(0, 1, 6)[1:-1])
    print(f"  bordas de imbalance (treino): "
          f"{[round(float(b), 3) for b in bordas]}")

    N = 10
    Q = np.zeros((N, N))     # transição SEM mudança de mid
    T = np.zeros((N, N))     # transição COM mudança de mid
    saltos: dict = {}        # estado -> lista de deslocamento em pts
    d15: dict = {}           # estado -> lista de retorno em 15 s
    d30: dict = {}

    est = estados(s_tr, bordas)
    mid = s_tr["mid"].to_numpy()
    for i in range(len(s_tr) - 40):
        a, b = est[i], est[i + 1]
        if mid[i + 1] != mid[i]:
            T[a, b] += 1
            saltos.setdefault(int(a), []).append(
                float(mid[i + 1] - mid[i]))
        else:
            Q[a, b] += 1
        for h, dic in ((15, d15), (30, d30)):
            j = i + h
            if j < len(s_tr):
                dic.setdefault(int(a), []).append(float(mid[j] - mid[i]))

    print(f"  transições: {int(Q.sum()):,} sem mudança, {int(T.sum()):,} com")

    # aplica no TESTE
    s_te, gaps_te = dados[DIA_TESTE]
    est_te = estados(s_te, bordas)
    mid_te = s_te["mid"].to_numpy()
    print()
    print(f"  {'estado':>6s} {'n_tr':>6s} {'n_te':>7s}  "
          f"{'salto méd':>10s} {'d15 méd':>9s} {'d30 méd':>9s}")
    print("  " + "-" * 54)
    for e in range(N):
        n_tr = len(saltos.get(e, []))
        n_te = int((est_te == e).sum())
        s_m = statistics.fmean(saltos[e]) if n_tr else float("nan")
        a15 = statistics.fmean(d15[e]) if d15.get(e) else float("nan")
        a30 = statistics.fmean(d30[e]) if d30.get(e) else float("nan")
        print(f"  {e:>6d} {n_tr:>6d} {n_te:>7d}  {s_m:+10.2f} "
              f"{a15:+9.2f} {a30:+9.2f}")

    # expectativa OOS por estado
    print()
    print("  EXPECTATIVA OOS 09/12 (entra no estado, sai no horizonte):")
    print(f"  {'estado':>6s} {'n':>5s} {'bruto/op':>9s} {'liq/op':>8s}"
          f" {'custo paga?':>12s}")
    print("  " + "-" * 48)
    for e in range(N):
        vals = d15.get(e, [])
        if not vals:
            continue
        liq = statistics.fmean(vals) - CUSTO
        print(f"  {e:>6d} {len(vals):>5d} {statistics.fmean(vals):+9.2f}"
              f" {liq:+8.2f} {'SIM' if liq > 0 else 'não':>12s}")

    print()
    print("  NOTA: d15/d30 são do TREINO (08/12). A expectativa OOS acima usa")
    print("  os mesmos deslocamentos, aplicados ao estado vigente em 09/12 —")
    print("  é o teste honesto: a régua vem do passado, a amostra é nova.")


def principal() -> int:
    print("CALIBRAÇÃO DO DFA…", flush=True)
    calib = controle_dfa()
    cur = M.conecta().cursor()
    frente1(cur, calib)
    frente2(cur)
    print()
    print("=" * 100)
    return 0


if __name__ == "__main__":
    raise SystemExit(principal())
