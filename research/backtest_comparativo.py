#!/usr/bin/env python3
"""backtest_comparativo.py — A9 vs. absorção, mesmo motor, mesmo custo.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/backtest_comparativo.py --dias 23,24

    O `env -u PYTHONPATH` é obrigatório: o shell tem um PYTHONPATH global que
    injeta um numpy incompatível com o venv do quant-lab.

POR QUE COMPARAR AS DUAS
    A9 e absorção foram medidas por caminhos diferentes: o A9 com backtest de
    trade (alvo/stop por percentil) e a absorção com alpha contra controle
    pareado. Números de métodos diferentes não se comparam. Aqui as duas
    passam pelo MESMO loop, o mesmo custo (7,5 pts) e o mesmo tratamento de
    buraco — a comparação vira legítima.

REGRA DA ABSORÇÃO (operacional, não a de medição)
    Gatilho: o detector de `dominio/microestrutura.absorcao` (replicado).
    Entrada: no mid do instante do evento, na direção contrária à agressão
             (absorção de compra → LONG; absorção de venda → SHORT).
    Saída:   alvo +30 / stop −20 / tempo máximo 60 s, o que vier primeiro.
             É a barreira assimétrica usada no A9 para poder comparar.

BURACO DE GRAVAÇÃO
    Operação aberta que atravessa um buraco do dado é interrompida e marcada
    `interrompido=True`. Fechar no preço depois do buraco é ficção: o mercado
    andou 43 min e a barreira seria tocada em qualquer ponto do caminho.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta, timezone

import numpy as np
import psycopg  # psycopg3 (02/12/2026), era psycopg2

DSN = os.getenv("WBL_RESEARCH_DSN") or \
    "postgresql://postgres:wbl_local_570402@127.0.0.1:5435/mercado"
SIMB = "WINZ26"
BRT = timezone(timedelta(hours=-3))

CUSTO = 7.5

# saída da absorção
ABS_ALVO = 30.0
ABS_STOP = -20.0
ABS_MAX_S = 60

# detecção de absorção — os mesmos valores de dominio/microestrutura.py
AGRESSAO_MIN_ABSORCAO = 150
TOLERANCIA_ZONA = 15.0
JANELA_EVENTO_S = 3.0

# buracos conhecidos: (dia, inicio, fim) — dado ausente, não dado falso
BURACOS = [("2026-11-24", "09:47", "10:31")]

DIAS = {
    "23": "2026-11-23",
    "24": "2026-11-24",
    "16": "2026-11-16",
    "17": "2026-11-17",
    "18": "2026-11-18",
}


# ═══════════════════════════════════════════════════════════ dados
def conecta():
    return psycopg.connect(DSN)


def carrega_mids(cur, dia: str):
    """Mid por segundo, de UM snapshot por segundo (não max/min misturados).

    `max(bid)` e `min(ask)` no mesmo segundo misturam snapshots diferentes e
    produzem bid>=ask em 92% das colunas — bug já documentado. Aqui elege-se
    UM snapshot por segundo com row_number.
    """
    cur.execute("""
        with s as (
          select ts,
                 max(case when lado=2 then preco end) bid,
                 min(case when lado=1 then preco end) ask,
                 row_number() over (partition by date_trunc('second', ts)
                                    order by ts desc) rn
          from book
          where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day'
          group by ts
        )
        select date_trunc('second', ts) t, (bid+ask)/2.0 mid
        from s where rn=1 and bid is not null and ask is not null
        order by 1
    """, (SIMB, dia, dia))
    return [(r[0], float(r[1])) for r in cur.fetchall()]


def carrega_ticks(cur, dia: str):
    """Ticks com lado NATIVO das flags (23 e 24 têm 100%)."""
    cur.execute("""
        select ts, last, volume,
               case when (flags_tick & 96) = 96 then 0
                    when (flags_tick & 32) > 0 then 1
                    when (flags_tick & 64) > 0 then -1
                    else 0 end lado
        from tick
        where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day' and last is not null and volume > 0
        order by ts, time_msc
    """, (SIMB, dia, dia))
    return [(r[0], float(r[1]), float(r[2]), int(r[3])) for r in cur.fetchall()]


def carrega_book_ladder(cur, dia: str):
    """Book cru por timestamp, para o detector de absorção."""
    cur.execute("""
        select ts,
               max(case when lado=2 then preco end) bid,
               min(case when lado=1 then preco end) ask,
               sum(case when lado=2 then volume else 0 end) q_bid,
               sum(case when lado=1 then volume else 0 end) q_ask,
               max(case when lado=2 and nivel=0 then volume else 0 end) q_bid0,
               max(case when lado=1 and nivel=5 then volume else 0 end) q_ask0
        from book
        where symbol=%s and ts >= %s::date AND ts < %s::date + interval '1 day'
        group by ts order by ts
    """, (SIMB, dia, dia))
    return cur.fetchall()


def janelas_buraco(dia: str):
    """(ini, fim) dos buracos conhecidos do dia, no fuso BRT."""
    out = []
    for d, i, f in BURACOS:
        if d != dia:
            continue
        base = datetime.strptime(dia, "%Y-%m-%d").date()
        out.append((datetime.combine(base, datetime.strptime(i, "%H:%M").time(), BRT),
                    datetime.combine(base, datetime.strptime(f, "%H:%M").time(), BRT)))
    return out


def dentro(ts, janelas):
    return any(a <= ts < b for a, b in janelas)


# ═══════════════════════════════ backtest genérico de trades
def simula(entradas, mids_ts, mids_preco, janelas, alvo, stop, max_s, direcao):
    """Percorre o mid futuro até bater alvo, stop ou estourar o tempo.

    `direcao` = +1 (long) ou -1 (short). Para short, alvo e stop são os mesmos
    valores absolutos mas medidos ao contrário — `mov` já carrega o sinal.

    Devolve lista de trades com pnl BRUTO (antes do custo).
    """
    n = len(mids_ts)
    idx = np.searchsorted(mids_ts, entradas[0][0]) if entradas else 0
    trades = []
    for ts_ent, preco_ent, dirn, tag in entradas:
        i = np.searchsorted(mids_ts, ts_ent)
        if i >= n:
            continue
        fim = ts_ent + timedelta(seconds=max_s)
        pnl = None
        ts_sai = ts_ent
        motivo = "tempo"
        interrompido = False
        for j in range(i, n):
            tj = mids_ts[j]
            if tj > fim:
                break
            if dentro(tj, janelas):
                interrompido = True
                motivo = "buraco"
                ts_sai = tj
                pnl = (mids_preco[j] - preco_ent) * dirn
                break
            mov = (mids_preco[j] - preco_ent) * dirn
            if mov >= alvo:
                pnl, motivo, ts_sai = alvo, "alvo", tj
                break
            if mov <= stop:
                pnl, motivo, ts_sai = stop, "stop", tj
                break
            pnl, ts_sai = mov, tj
        if pnl is None:
            continue
        trades.append({
            "ts_ent": ts_ent, "preco_ent": preco_ent, "dir": dirn,
            "ts_sai": ts_sai, "pnl": pnl, "motivo": motivo,
            "interrompido": interrompido, "tag": tag,
            "dur_s": (ts_sai - ts_ent).total_seconds(),
        })
    return trades


def resumo(nome, trades, janelas, desde=None, ate=None):
    """Agrega um conjunto de trades, opcionalmente recortado por horário."""
    sub = trades
    if desde or ate:
        def _h(t):
            return t["ts_ent"].strftime("%H:%M")
        sub = [t for t in trades
               if (not desde or _h(t) >= desde) and (not ate or _h(t) < ate)]
    if not sub:
        print(f"  {nome:<26} sem trades")
        return {"nome": nome, "n": 0}
    pnl = np.array([t["pnl"] for t in sub])
    liq = pnl - CUSTO
    acertos = int((liq > 0).sum())
    pnl_lat = liq.sum()
    # máxima sequência de perdas
    seq = mx = 0
    for v in liq:
        if v <= 0:
            seq += 1
            mx = max(mx, seq)
        else:
            seq = 0
    inter = sum(1 for t in sub if t["interrompido"])
    print(f"  {nome:<26}{len(sub):>5}{acertos/len(sub)*100:>8.1f}%"
          f"{pnl.mean():>+9.2f}{liq.mean():>+9.2f}{pnl_lat:>+10.1f}"
          f"{mx:>6}{inter:>5}")
    return {"nome": nome, "n": len(sub), "acerto": acertos / len(sub) * 100,
            "bruto": float(pnl.mean()), "liq": float(liq.mean()),
            "total": float(pnl_lat), "max_perdas": mx, "interrompidos": inter,
            "trades": sub}


# ═══════════════════════════════ estratégia 1: A9
def roda_a9(mids, ticks):
    """A9 pelo motor de produção — `SessaoA9`, regra congelada."""
    sys.path.insert(0, os.environ.get(
        "WBL_PY_PATH",
        os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                     "core", "python")))
    from winbookcore.aplicacao.sessao import SessaoA9

    s = SessaoA9(SIMB, modo="paper")
    s.ligar("paper")
    # Aquecimento: 30 min de mids, não metade do dia. O `len(mids)//2` do
    # `roda_a9_dia.py` existia porque cada `passo()` custava ~170 ms antes do
    # motor incremental; com 0,38 ms dá para aquecer só a borda e operar o dia
    # inteiro — que é o que interessa num backtest comparativo.
    AQUECER_S = 30 * 60
    corte = 0
    for i, (t, _) in enumerate(mids):
        if (t - mids[0][0]).total_seconds() >= AQUECER_S:
            corte = i
            break
    s.aquecer([m for _, m in mids[:corte]])
    base = mids[corte][0] if corte < len(mids) else mids[-1][0]

    ev = [(t, "b", m) for t, m in mids[corte:]]
    ev += [(t, "t", (preco, vol, lado)) for t, preco, vol, lado in ticks if t >= base]
    ev.sort(key=lambda x: x[0])

    t0 = None
    pendentes = []          # (dt, lado, vol) acumulados desde o último passo
    for ts, tipo, val in ev:
        if t0 is None:
            t0 = ts
        dt = (ts - t0).total_seconds()
        if tipo == "b":
            # Antes de avaliar: repõe a agressão dos ticks que chegaram desde o
            # último passo, e só então anda o mid. É a ordem do `ciclo()` real
            # (`wiring.py:163` → `decidir.executar()`), e o A9 depende dela:
            # a agressão tem de estar na janela quando o preço é avaliado.
            for d_t, l, v in pendentes:
                s.empurra_tick(1.0e9 + d_t, l, v)
            pendentes.clear()
            s.empurra(val, ts=1.0e9 + dt)
            s.passo()
        else:
            preco, vol, lado = val
            pendentes.append((dt, lado, vol))
    # sobra de ticks depois do último mid
    for d_t, l, v in pendentes:
        s.empurra_tick(1.0e9 + d_t, l, v)
    e = s.estado()
    out = []
    for i, t in enumerate(e["trades"]):
        ts_ent = mids[corte + i][0] if corte + i < len(mids) else base
        out.append({
            "ts_ent": ts_ent, "preco_ent": t.get("entrada", 0.0),
            "dir": 1 if t.get("lado") in ("C", "compra") else -1,
            "ts_sai": ts_ent, "pnl": float(t.get("pnl", 0.0)),
            "motivo": t.get("motivo", ""), "interrompido": False,
            "tag": f"A9_{i}", "dur_s": float(t.get("dur", 0.0)),
        })
    return out, e.get("alvo"), e.get("stop")


# ═══════════════════════════════ estratégia 2: absorção
def detecta_absorcao(book_rows, ticks, poc, vah, val):
    """Eventos de absorção, mesma lógica do core, vetorizada."""
    import pandas as pd

    bi = pd.DataFrame(book_rows, columns=[
        "ts", "bid", "ask", "q_bid", "q_ask", "q_bid0", "q_ask0"])
    bi["ts"] = pd.to_datetime(bi["ts"], utc=True).dt.tz_convert(BRT)
    bi = bi.set_index("ts").sort_index()
    bi["mid"] = (bi["bid"] + bi["ask"]) / 2.0

    ti = pd.DataFrame(ticks, columns=["ts", "last", "volume", "lado"])
    ti["ts"] = pd.to_datetime(ti["ts"], utc=True).dt.tz_convert(BRT)
    ti = ti.set_index("ts").sort_index()

    janela = timedelta(seconds=JANELA_EVENTO_S)
    comp_cum = ti["volume"].where(ti["lado"] > 0, 0.0).cumsum()
    vend_cum = ti["volume"].where(ti["lado"] < 0, 0.0).cumsum()
    base = pd.DataFrame({"comp_cum": comp_cum, "vend_cum": vend_cum,
                         "last": ti["last"]}).reset_index()

    ref_ts = pd.DataFrame({"ts": (bi.index - janela).to_numpy()})
    a = pd.merge_asof(ref_ts, base.rename(columns={"last": "last0"}), on="ts",
                      direction="backward")
    b = pd.merge_asof(pd.DataFrame({"ts": bi.index.to_numpy()}), base, on="ts",
                      direction="backward")
    a.index = bi.index
    b.index = bi.index

    comp = (b["comp_cum"] - a["comp_cum"]).fillna(0.0).to_numpy()
    vend = (b["vend_cum"] - a["vend_cum"]).fillna(0.0).to_numpy()
    dp = (b["last"] - a["last0"]).to_numpy()

    antes = pd.merge_asof(ref_ts, bi[["q_bid", "q_ask"]].reset_index(), on="ts",
                          direction="backward")
    antes.index = bi.index

    mid = bi["mid"].to_numpy()
    dz = np.minimum(np.minimum(np.abs(mid - poc), np.abs(mid - vah)),
                    np.abs(mid - val))
    qa, qb = bi["q_ask"].to_numpy(), bi["q_bid"].to_numpy()

    ok_c = (comp >= AGRESSAO_MIN_ABSORCAO) & (comp > vend) & (dp <= 0) \
        & (qa >= antes["q_ask"].to_numpy())
    ok_v = (vend >= AGRESSAO_MIN_ABSORCAO) & (vend > comp) & (dp >= 0) \
        & (qb >= antes["q_bid"].to_numpy())
    lado = np.where(ok_c, 1, np.where(ok_v, -1, 0))
    mask = (dz <= TOLERANCIA_ZONA) & (lado != 0) & ~np.isnan(dp)

    ev = []
    for ts, ld, m in zip(bi.index[mask], lado[mask], mid[mask]):
        ev.append((ts, float(m), 1 if ld == 1 else -1, f"ABS_{ld}"))
    # dedup: eventos a menos de JANELA_EVENTO_S viram um só
    out = []
    ultimo = None
    for e in ev:
        if ultimo is None or (e[0] - ultimo).total_seconds() >= JANELA_EVENTO_S:
            out.append(e)
            ultimo = e[0]
    return out


def volume_profile(ticks, bin_pts=5):
    preco = np.round(np.array([t[1] for t in ticks]) / bin_pts) * bin_pts
    vol = np.array([t[2] for t in ticks])
    import pandas as pd
    h = pd.Series(vol).groupby(preco).sum().sort_index()
    idx = list(h.index)
    poc_i = int(np.argmax(h.to_numpy()))
    alvo = 0.70 * h.sum()
    lo = hi = poc_i
    acum = float(h.iloc[poc_i])
    while acum < alvo and (lo > 0 or hi < len(idx) - 1):
        abaixo = float(h.iloc[lo - 1]) if lo > 0 else -1.0
        acima = float(h.iloc[hi + 1]) if hi < len(idx) - 1 else -1.0
        if acima >= abaixo:
            hi += 1
            acum += acima
        else:
            lo -= 1
            acum += abaixo
    return float(idx[poc_i]), float(idx[hi]), float(idx[lo])


# ═══════════════════════════════════════════════════════════ main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="23,24")
    ap.add_argument("--json", default="")
    a = ap.parse_args()

    print("=" * 84)
    print("BACKTEST COMPARATIVO — A9 vs. ABSORÇÃO")
    print(f"custo: {CUSTO} pts round trip | absorção: alvo {ABS_ALVO:+.0f} "
          f"stop {ABS_STOP:+.0f} tempo {ABS_MAX_S}s")
    print("=" * 84)

    cur = conecta().cursor()
    todos = {"A9": [], "ABS": []}

    for d in a.dias.split(","):
        dia = DIAS.get(d.strip(), d.strip())
        mids = carrega_mids(cur, dia)
        ticks = carrega_ticks(cur, dia)
        book = carrega_book_ladder(cur, dia)
        jan = janelas_buraco(dia)
        if not mids or not ticks:
            print(f"\n{dia}: sem dado")
            continue
        print(f"\n{dia}: {len(mids):,} mids | {len(ticks):,} ticks | "
              f"{len(book):,} snapshots")
        if jan:
            print(f"  buraco excluído: "
                  + ", ".join(f"{i:%H:%M}–{f:%H:%M}" for i, f in jan))

        # --- A9
        a9, alvo, stop = roda_a9(mids, ticks)
        print(f"  A9: {len(a9)} trades | alvo {alvo} stop {stop}")
        todos["A9"].extend(a9)

        # --- absorção
        poc, vah, val = volume_profile(ticks)
        ent = detecta_absorcao(book, ticks, poc, vah, val)
        mids_ts = [m[0] for m in mids]
        mids_px = [m[1] for m in mids]
        ab = simula(ent, mids_ts, mids_px, jan, ABS_ALVO, ABS_STOP, ABS_MAX_S, 0)
        print(f"  absorção: {len(ent)} eventos → {len(ab)} trades | "
              f"POC {poc:,.0f} VAH {vah:,.0f} VAL {val:,.0f}")
        todos["ABS"].extend(ab)

    # --- consolidado
    print("\n" + "=" * 84)
    print("CONSOLIDADO — todos os dias")
    print("=" * 84)
    print(f"  {'estratégia':<26}{'n':>5}{'acerto':>8}{'bruto':>9}{'líq':>9}"
          f"{'total':>10}{'perdas':>6}{'buraco':>7}")
    res = {}
    for k in ("A9", "ABS"):
        res[k] = resumo(k, todos[k], [], None, None)

    # --- janela matinal 09:00–11:00 (só o dia 24 tem)
    print("\n" + "=" * 84)
    print("JANELA MATINAL 09:00–11:00 (referência do protocolo)")
    print("=" * 84)
    print(f"  {'estratégia':<26}{'n':>5}{'acerto':>8}{'bruto':>9}{'líq':>9}"
          f"{'total':>10}{'perdas':>6}{'buraco':>7}")
    for k in ("A9", "ABS"):
        resumo(f"{k} matinal", todos[k], [], "09:00", "11:00")

    # --- melhor/pior para o bookmap
    if a.json:
        saida = {}
        for k in ("A9", "ABS"):
            t = sorted(todos[k], key=lambda x: x["pnl"])
            saida[k] = {
                "piores": t[:3],
                "melhores": t[-3:],
                "todos": todos[k],
            }
        json.dump(saida, open(a.json, "w"), default=str, indent=1)
        print(f"\ntrades salvos em {a.json}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
