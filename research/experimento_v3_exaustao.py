#!/usr/bin/env python3
"""experimento_v3_exaustao.py — 3 alavancas estruturais sobre a Exaustão v2.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/experimento_v3_exaustao.py --dias 2026-11-23,2026-11-24,2026-11-25,2026-11-26

O QUE A v2 DEIXOU
    Exaustão é o único gatilho que passou nos três controles (horário, drift,
    dia a dia): alpha +3,75 com t=2,82 e n=735. Mas o bruto é +2,96 e o custo
    7,5 — lacuna de ~4,5 pts. Dobrar a barreira não moveu o alpha.

    A v3 NÃO busca gatilho novo. Testa três alavancas que atacam a lacuna:
      1. confluência de contexto — filtrar os 735 eventos
      2. execução passiva realista — reduzir o custo de 7,5 para 2,5
      3. saída assimétrica — stop curto com alvo no POC/VWAP

O QUE É UMA ALAVANCA HONESTA
    Nenhuma delas pode ser "escolhida depois de ver o resultado". Cada uma é
    medida em TODOS os recortes e reportada inteira — inclusive os recortes
    que pioram. Escolher o melhor recorte depois é como o +6,71 da v1 virou
    76% drift.

TRÊS CONTROLES OBRIGATÓRIOS (herdados da v2)
    1. pareado por horário — mesmo bucket de 30 min
    2. drift — instantes aleatórios do mesmo dia, mesma direção
    3. recorte por dia — o alpha sobrevive em cada dia separado?
"""
from __future__ import annotations

import argparse
import os
import random
import sys
from datetime import timedelta

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_v2_microestrutura as M  # noqa: E402

# CUSTO VEM DO DOMÍNIO (08/12/2026 — era 7,50 literal)
# Retorno medido como deslocamento de preço, sem cruzar o book -> cobra o
# round-trip inteiro (10,06), não 7,50. Ver `motores`.`CUSTO`.
CUSTO_PADRAO = M.CUSTO
CUSTO_PASSIVO = 2.5          # taxas + saída; entrada passiva não paga spread
JANELAS_PASSIVAS = (5, 10)   # segundos de expiração da ordem limit
ALVO_CAP = 150.0
STOP_CURTO = 25.0
HORIZONTE = 600
N_CONTROLE = 30
SEMENTE = 20261126


# ═══════════════════════════════ alavanca 1: confluência
def cortes_contexto(s: pd.DataFrame, ev: list, poc, vah, val, vwap) -> pd.DataFrame:
    """Anota cada evento com o contexto em que ele nasceu."""
    linhas = []
    for e in ev:
        i = e["i"]
        r = s.iloc[i]
        dist = min(abs(r["mid"] - vah), abs(r["mid"] - val),
                   abs(r["mid"] - poc), abs(r["mid"] - vwap))
        ts = e["ts"]
        hora = ts.hour
        # força da pernada: amplitude do mid nos 5 min anteriores
        i0 = max(0, i - 300)
        janela = s["mid"].iloc[i0:i + 1]
        esticada = float(janela.max() - janela.min()) if len(janela) else 0.0
        linhas.append({**e, "dist_estrutura": dist, "hora": hora,
                       "esticada": esticada,
                       "manha": 9 <= hora < 12})
    df = pd.DataFrame(linhas)
    if df.empty:
        return df
    # tercis de "esticada" DENTRO do conjunto — não é limiar fixo
    q1, q2 = df["esticada"].quantile([1 / 3, 2 / 3])
    df["forca"] = np.where(df["esticada"] <= q1, "fraca",
                           np.where(df["esticada"] <= q2, "media", "forte"))
    df["perto"] = df["dist_estrutura"] <= 50.0
    return df


# ═══════════════════════════════ alavanca 2: execução passiva
def simula_passiva(s: pd.DataFrame, i0: int, lado: int, janela_s: int,
                   ticks: pd.DataFrame | None = None):
    """Ordem limit na fila do topo, com expiração. Modelo conservador.

    DEVOLVE (preco_entrada, i_fill) ou None.

    TRÊS ERROS CORRIGIDOS, todos medidos no dia 26:

    1. Entrar no `mid`. Impossível: ordem limit fica no bid ou no ask. Inflava
       o resultado em meio spread por trade.

    2. Fill por `last <= bid`. Ruim: 52% dos ticks têm `last <= bid` e 37% têm
       `last == bid` — o `last` é o último negócio da fila, não o preço atual.
       Dava fill de 100% e não distinguia nada.

    3. Fill por "bid caiu ao nível". Ainda otimista: o bid oscila 5 pts o tempo
       todo. Dava 97% de fill.

    MODELO AGORA (o que uma corretora faz de verdade):
      - A ordem entra no FIM da fila do nível `preco_ent`.
      - Só executa se o volume NEGOCIADO contra esse nível, na janela, for
        maior que a fila que estava à frente (não temos a posição exata; usamos
        a fila inteira do topo como proxy — conservador).
      - O preço de entrada É o nível da ordem, não o mid.
      - Seleção adversa embutida: só enche quando o mercado vem contra.
    """
    if i0 >= len(s):
        return None
    ts = s.index
    fim = ts[i0] + timedelta(seconds=janela_s)
    r0 = s.iloc[i0]
    if lado > 0:
        preco_ent = float(r0["bid"])
        fila_frente = float(r0["qbid0"])
    else:
        preco_ent = float(r0["ask"])
        fila_frente = float(r0["qask0"])

    if ticks is None or not len(ticks):
        return None

    jan = ticks[(ticks["ts"] > ts[i0]) & (ticks["ts"] <= fim)]
    if jan.empty:
        return None

    # Volume que NEGOCIOU contra o nosso lado, no nível ou além dele.
    if lado > 0:
        contra = jan[(jan["last"] <= preco_ent) & (jan["lado"] < 0)]
    else:
        contra = jan[(jan["last"] >= preco_ent) & (jan["lado"] > 0)]
    if contra.empty:
        return None

    # Executa quando o volume contra consome a fila à frente. Agregado na
    # janela: sem posição exata na fila, esta é a hipótese conservadora
    # (a ordem está no FIM; só enche se TODO o resto sair).
    acum = 0.0
    for _, t in contra.iterrows():
        acum += float(t["volume"])
        if acum >= fila_frente:
            i_f = ts.searchsorted(t["ts"])
            return (preco_ent, max(i0, i_f))
    return None


def mede_desde(s: pd.DataFrame, i0: int, preco: float, lado: int,
               alvo: float, stop: float, horizonte_s: int) -> float | None:
    """Resultado a partir do preço de entrada explícito (entrada passiva)."""
    ts = s.index
    if i0 >= len(ts):
        return None
    fim = ts[i0] + timedelta(seconds=horizonte_s)
    i_fim = ts.searchsorted(fim, side="right")
    if i_fim <= i0:
        return 0.0
    mov = (s["mid"].iloc[i0:i_fim].to_numpy() - preco) * lado
    ia = np.flatnonzero(mov >= alvo)
    is_ = np.flatnonzero(mov <= -stop)
    if len(ia) and (not len(is_) or ia[0] < is_[0]):
        return float(alvo)
    if len(is_):
        return float(-stop)
    return float(mov[-1])


# ═══════════════════════════════ alavanca 3: saída assimétrica
def mede_alvo_dinamico(s: pd.DataFrame, i0: int, lado: int, poc, vwap,
                       stop=STOP_CURTO, cap=ALVO_CAP,
                       horizonte_s=HORIZONTE) -> tuple[float, str] | None:
    """Stop curto; alvo no POC/VWAP na direção do trade, com cap.

    A ideia: em vez de alvo fixo, sair quando o preço chega na estrutura
    que "deve" ser visitada (rotação à média). Se a estrutura estiver mais
    longe que o cap, usa o cap.

    Alvo = estrutura mais próxima NA DIREÇÃO do trade, limitada ao cap.
    """
    if i0 >= len(s):
        return None
    p0 = s["mid"].iloc[i0]
    alvos = [v for v in (poc, vwap) if np.isfinite(v)]
    cand = [(v - p0) * lado for v in alvos]
    cand = [c for c in cand if c > 0]        # só à frente
    alvo = min(min(cand), cap) if cand else cap
    r = mede_desde(s, i0, p0, lado, alvo, stop, horizonte_s)
    if r is None:
        return None
    return r, ("estrutura" if cand and min(cand) <= cap else "cap")


# ═══════════════════════════════ controles
def controle_horario(s: pd.DataFrame, ts0, lado, rng, n=N_CONTROLE):
    vals = []
    for _ in range(n):
        t = ts0 + timedelta(seconds=rng.randint(-120, 120))
        i = s.index.searchsorted(t)
        if i >= len(s):
            continue
        v = M.mede(s, i, lado, None, None)
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else np.nan


def controle_drift(s: pd.DataFrame, lado, rng, n=20):
    vals = []
    for _ in range(n):
        i = rng.randrange(len(s))
        v = M.mede(s, i, lado, None, None)
        if v is not None:
            vals.append(v)
    return float(np.mean(vals)) if vals else np.nan


def tabela(titulo: str, df: pd.DataFrame, custo: float, col: str = "ret"):
    """Imprime n, acerto, bruto, líquido, alpha horário e alpha drift."""
    if df.empty:
        print(f"\n{titulo}: sem eventos")
        return
    print(f"\n{titulo}")
    print(f"  {'recorte':<26}{'n':>5}{'acerto':>8}{'bruto':>9}{'líq':>9}"
          f"{'ctrl':>8}{'ALPHA':>9}")
    print("  " + "-" * 72)
    for nome, sub in df.groupby("recorte", sort=False):
        r = sub[col].to_numpy()
        c = sub["ctrl"].dropna().to_numpy()
        alpha = r.mean() - c.mean() if len(c) else np.nan
        print(f"  {nome:<26}{len(sub):>5}{(r > 0).mean()*100:>7.1f}%"
              f"{r.mean():>+9.2f}{r.mean()-custo:>+9.2f}"
              f"{c.mean() if len(c) else np.nan:>+8.2f}{alpha:>+9.2f}")


def carrega_ticks_com_quote(cur, dia: str) -> pd.DataFrame:
    """Ticks COM bid/ask — necessário para simular fill de ordem limit.

    `motor_v2.carrega_ticks` traz só `last`, que basta para medir alpha mas
    não para decidir se um negócio executou no bid. Aqui a tabela `tick` já
    tem bid e ask na MESMA linha (o book é que é separado).
    """
    cur.execute("""
        select ts, last, volume, bid, ask,
               case when (flags_tick & 96) = 96 then 0
                    when (flags_tick & 32) > 0 then 1
                    when (flags_tick & 64) > 0 then -1
                    else 0 end lado
        from tick
        where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day' and last is not null and volume > 0
          and bid > 0 and ask > bid
        order by ts, time_msc
    """, (M.SIMB, dia, dia))
    df = pd.DataFrame(cur.fetchall(),
                      columns=["ts", "last", "volume", "bid", "ask", "lado"])
    df["ts"] = pd.to_datetime(df["ts"], utc=True).dt.tz_convert(M.BRT)
    return df

def main() -> int:  # noqa: PLR0912, PLR0915
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="2026-11-23,2026-11-24,2026-11-25,2026-11-26")
    ap.add_argument("--hora-ini", default="09:00")
    ap.add_argument("--hora-fim", default="16:10")
    a = ap.parse_args()
    dias = [d.strip() for d in a.dias.split(",") if d.strip()]
    rng = random.Random(SEMENTE)

    print("=" * 80)
    print("v3 — TRÊS ALAVANCAS SOBRE A EXAUSTÃO v2")
    print("=" * 80)

    cur = M.conecta().cursor()
    todos = []
    for dia in dias:
        tk = M.carrega_ticks(cur, dia)
        bk = M.carrega_book(cur, dia)
        if tk.empty or bk.empty:
            print(f"\n{dia}: sem dados")
            continue
        tk = M.recorta_buraco(tk, dia)
        bk = M.recorta_buraco(bk, dia)
        h0 = pd.Timestamp(f"{dia} {a.hora_ini}", tz=M.BRT)
        h1 = pd.Timestamp(f"{dia} {a.hora_fim}", tz=M.BRT)
        tk = tk[(tk["ts"] >= h0) & (tk["ts"] < h1)]
        bk = bk[(bk["ts"] >= h0) & (bk["ts"] < h1)]
        if tk.empty or bk.empty:
            continue

        # ticks COM bid/ask: necessários só para o fill da execução passiva
        ticks_dia = carrega_ticks_com_quote(cur, dia)
        ticks_dia = M.recorta_buraco(ticks_dia, dia)
        ticks_dia = ticks_dia[(ticks_dia["ts"] >= h0) & (ticks_dia["ts"] < h1)]
        s = M.monta_sensores(tk, M.pivot_book(bk))
        poc, vah, val = M.estruturas(tk)
        vwap = float(s["vwap"].dropna().iloc[-1]) if s["vwap"].notna().any() else poc

        ev = M.gatilho_exaustao(s)
        for e in ev:
            e["dia"] = dia
        ev = M.trava_espacial(sorted(ev, key=lambda x: x["ts"]))
        if not ev:
            print(f"\n{dia}: nenhum evento de exaustão")
            continue

        ctx = cortes_contexto(s, ev, poc, vah, val, vwap)
        print(f"\n{dia}: {len(ev)} eventos de exaustão | "
              f"POC {poc:,.0f} VAH {vah:,.0f} VAL {val:,.0f}")

        # ── baseline (alavanca 0): igual à v2, barreira fixa
        linhas = []
        for _, e in ctx.iterrows():
            i, lado = int(e["i"]), int(e["lado"])
            r = M.mede(s, i, lado, poc, vwap)
            if r is None:
                continue
            row = e.to_dict()
            row["ret"] = r
            row["ctrl"] = controle_horario(s, e["ts"], lado, rng)
            row["drift"] = controle_drift(s, lado, rng)
            row["metodo"] = "fixa"

            # ── alavanca 2: passiva
            for jan in JANELAS_PASSIVAS:
                fill = simula_passiva(s, i, lado, jan, ticks=ticks_dia)
                if fill is None:
                    row[f"pass_{jan}"] = np.nan
                    row[f"fill_{jan}"] = 0.0
                else:
                    px, i_f = fill
                    row[f"pass_{jan}"] = mede_desde(s, i_f, px, lado,
                                                    50.0, 25.0, 240)
                    row[f"fill_{jan}"] = 1.0

            # ── alavanca 3: stop curto + alvo dinâmico
            ad = mede_alvo_dinamico(s, i, lado, poc, vwap, stop=STOP_CURTO,
                                    cap=ALVO_CAP, horizonte_s=HORIZONTE)
            row["dinamico"] = ad[0] if ad else np.nan
            row["alvo_tipo"] = ad[1] if ad else "—"
            linhas.append(row)
        todos += linhas
        print(f"  medidos: {len(linhas)}")

    if not todos:
        print("\nnenhum evento")
        return 1

    df = pd.DataFrame(todos)
    df["lado_nome"] = np.where(df["lado"] > 0, "LONG", "SHORT")

    # ══════════════════ ALAVANCA 1 — confluência
    print("\n" + "=" * 80)
    print("ALAVANCA 1 — CONFLUÊNCIA DE CONTEXTO (filtra os eventos)")
    print("=" * 80)
    d1 = df.copy()
    d1["recorte"] = "TODOS"
    tabela("baseline: todos os eventos", d1, CUSTO_PADRAO)

    for campo, rot in (("perto", "estrutura"), ("manha", "horário"),
                       ("forca", "força da pernada")):
        d = df.copy()
        if campo == "perto":
            d["recorte"] = np.where(d["perto"], "perto ≤50pts", "longe")
        elif campo == "manha":
            d["recorte"] = np.where(d["manha"], "manhã 09-12", "tarde 12-16")
        else:
            d["recorte"] = d["forca"]
        print()
        tabela(f"por {rot}", d, CUSTO_PADRAO)

    # ══════════════════ ALAVANCA 2 — execução passiva
    print("\n" + "=" * 80)
    print("ALAVANCA 2 — EXECUÇÃO PASSIVA (custo 2,5, mas com seleção adversa)")
    print("=" * 80)
    print(f"  {'janela':<12}{'fills':>8}{'fill rate':>11}{'bruto':>9}"
          f"{'líq 2,5':>9}{'vs ativa':>10}")
    print("  " + "-" * 60)
    base_bruto = df["ret"].mean()
    for jan in JANELAS_PASSIVAS:
        col = f"pass_{jan}"
        ok = df[col].notna()
        n_fill = int(ok.sum())
        if not n_fill:
            continue
        br = df.loc[ok, col].mean()
        print(f"  {jan}s{'':<9}{n_fill:>8}{100*n_fill/len(df):>10.1f}%"
              f"{br:>+9.2f}{br-CUSTO_PASSIVO:>+9.2f}{br-base_bruto:>+10.2f}")
    print(f"\n  ativa (custo 7,5): bruto {base_bruto:+.2f}, "
          f"líquido {base_bruto-CUSTO_PADRAO:+.2f}")

    # ══════════════════ ALAVANCA 3 — saída assimétrica
    print("\n" + "=" * 80)
    print("ALAVANCA 3 — STOP CURTO + ALVO NO POC/VWAP")
    print("=" * 80)
    d3 = df.dropna(subset=["dinamico"]).copy()
    d3["recorte"] = "alvo dinâmico"
    tabela("stop 25 / alvo POC-VWAP (cap 150) / 600s", d3, CUSTO_PADRAO)
    print("\n  distribuição do alvo usado:")
    for k, v in d3["alvo_tipo"].value_counts().items():
        print(f"    {k:<12}{v:>5}")
    print(f"\n  comparação com a barreira fixa +50/−25:")
    print(f"    fixa      bruto {df['ret'].mean():+7.2f}  "
          f"líq {df['ret'].mean()-CUSTO_PADRAO:+7.2f}")
    print(f"    dinâmica  bruto {d3['dinamico'].mean():+7.2f}  "
          f"líq {d3['dinamico'].mean()-CUSTO_PADRAO:+7.2f}")

    # ══════════════════ RECORTE POR DIA
    print("\n" + "=" * 80)
    print("RECORTE POR DIA — cada alavanca sobrevive separada?")
    print("=" * 80)
    print(f"  {'dia':<8}{'n':>5}{'fixa':>9}{'dinâmica':>11}{'ativa a':>10}"
          f"{'passiva':>10}")
    print("  " + "-" * 56)
    for dia in sorted(df["dia"].unique()):
        d = df[df["dia"] == dia]
        pas = d["pass_5"].mean() if f"pass_5" in d else np.nan
        print(f"  {dia[-5:]:<8}{len(d):>5}{d['ret'].mean():>+9.2f}"
              f"{d['dinamico'].mean():>+11.2f}{d['ret'].mean()-CUSTO_PADRAO:>+10.2f}"
              f"{pas-CUSTO_PASSIVO:>+10.2f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
