"""BOOKMAP POR TRADE — um PNG por operacao, janela de +-30 s.

O QUE MOSTRA
    Heatmap de liquidez (bid verde / ask vermelho) do book real, com:
      - linha do mid
      - marcador de ENTRADA (seta: direcao da operacao)
      - marcador de SAIDA (circulo: ganho=verde, perda=vermelho)
      - linha de STOP e de ALVO calculados a partir de risco_pts
      - linhas de referencia do dia ANTERIOR: POC, HVN, LVN
      - barra de agressao (volume comprador vs vendedor por segundo)
      - rodape com o resultado do trade

POR QUE +-30 s
    Janela curta o bastante para ver o instante; longa o bastante para ver como
    o preco chegou ao nivel. 60 s a 101 ms/snapshot = ~600 snapshots por
    coluna de 1 s, densidade suficiente para o heatmap nao ficar esburacado.

REFERENCIAS (POC/HVN/LVN)
    Sempre do dia ANTERIOR, congeladas. Usar o perfil do proprio dia seria
    look-ahead: o perfil so e conhecido no fechamento.

FONTE
    wbl-db: book (heatmap), tick (mid e agressao)
    /tmp/a9h2.json: os trades

USO
    WBL_RESEARCH_DSN="postgresql://..." \
      .venv/bin/python research/bookmap_trade.py [--dias 16,17,18] [--janela 30]
"""
import argparse
import json
import os
import sys
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import psycopg  # psycopg3 (02/12/2026), era psycopg2
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.patches import Rectangle

DSN = os.environ.get("WBL_RESEARCH_DSN")
if not DSN:
    sys.exit("defina WBL_RESEARCH_DSN")

TZ = "America/Sao_Paulo"
SYM = "WINZ26"
SAIDA = Path("/home/rui/Projetos/winbooklab/app/trades")
TRADES_JSON = "/tmp/a9h2.json"

ESC = 1.7
DPI = 110 * ESC

# PALETAS: alpha começa em 0.55, nao em 0.0.
# Com alpha 0 no primeiro stop, o valor 1 (celula com pouca liquidez — a
# MAIORIA das celulas) ficava invisivel e o heatmap inteiro desaparecia.
# Medido: o teste isolado deu imagem totalmente preta antes desta correcao.
# O "vazio" quem sinaliza e a mascara, nao a transparencia.
CMAP_BID = LinearSegmentedColormap.from_list("bid", [
    (0.00, (0.05, 0.22, 0.13, 0.55)),
    (0.25, (0.08, 0.45, 0.26, 0.85)),
    (0.50, (0.12, 0.65, 0.36, 0.95)),
    (0.75, (0.30, 0.86, 0.55, 1.00)),
    (1.00, (0.80, 1.00, 0.90, 1.00)),
])
CMAP_ASK = LinearSegmentedColormap.from_list("ask", [
    (0.00, (0.28, 0.10, 0.12, 0.55)),
    (0.25, (0.55, 0.12, 0.16, 0.85)),
    (0.50, (0.78, 0.18, 0.22, 0.95)),
    (0.75, (0.95, 0.40, 0.42, 1.00)),
    (1.00, (1.00, 0.84, 0.84, 1.00)),
])


def carrega_book(cur, t0, t1):
    """Celulas (segundo, preco, lado, volume) do book entre t0 e t1."""
    cur.execute(f"""
      with n as (
        select date_trunc('second', ts) s, preco, lado, volume
        from book where symbol=%s and ts >= %s and ts < %s
      )
      select extract(epoch from s), preco, lado, max(volume)
      from n group by 1,2,3 order by 1,2""", (SYM, t0, t1))
    return [(float(t), float(p), int(l), float(v or 0)) for t, p, l, v in cur.fetchall()]


def carrega_tick(cur, t0, t1):
    """(epoch, mid, volume_compra, volume_venda, last) por segundo."""
    cur.execute(f"""
      with t as (
        select date_trunc('second', ts) s,
          (bid+ask)/2.0 mid, last, volume, lado_inferido
        from tick where symbol=%s and ts >= %s and ts < %s
          and bid > 0 and ask > 0 and ask > bid
      )
      select extract(epoch from s),
        avg(mid),
        sum(volume) filter (where lado_inferido > 0),
        sum(volume) filter (where lado_inferido < 0),
        (array_agg(last order by s))[1]
      from t group by 1 order by 1""", (SYM, t0, t1))
    out = []
    for t, mid, c, v, last in cur.fetchall():
        out.append((float(t), float(mid), float(c or 0), float(v or 0), float(last or 0)))
    return out


def perfil_dia(cur, dia_iso):
    """Volume at Price do dia inteiro (referencia congelada)."""
    cur.execute(f"""
      select last, sum(volume) from tick
      where symbol=%s and volume>0 and (last::bigint %% 5)=0
        and (ts at time zone '{TZ}')::date = %s::date
      group by 1""", (SYM, dia_iso))
    vol = {float(p): float(v) for p, v in cur.fetchall()}
    if not vol:
        return None
    precos = sorted(vol)
    total = sum(vol.values())
    poc = max(vol, key=lambda k: vol[k])
    media = total / len(precos)

    hvn, lvn = [], []
    for i in range(3, len(precos) - 3):
        v = vol[precos[i]]
        esq = [vol[precos[i - k]] for k in (1, 2, 3)]
        drt = [vol[precos[i + k]] for k in (1, 2, 3)]
        if v >= 2.0 * media and all(v > x for x in esq + drt):
            if ((esq[0] > esq[1] > esq[2]) and (drt[0] > drt[1] > drt[2])) or v >= 3.0 * media:
                hvn.append(precos[i])
        if v <= 0.4 * media and all(v < x for x in esq + drt):
            if ((esq[0] < esq[1] < esq[2]) and (drt[0] < drt[1] < drt[2])) or v <= 0.2 * media:
                lvn.append(precos[i])
    return {"poc": poc, "hvn": hvn, "lvn": lvn}


def desenha(tr, cells, ticks, ref, janela, destino):
    t_ent = tr["_t_ent"]
    t_sai = tr["_t_sai"]
    # A janela precisa cobrir o trade INTEIRO + o contexto de +/-janela.
    # Trade de 73 s com janela de 30 s deixava a saida fora do grafico.
    ini = min(t_ent - janela, t_sai - janela * 0.35)
    fim = max(t_sai + janela * 0.35, t_ent + janela)
    dur = fim - ini

    sub = [c for c in cells if ini <= c[0] < fim]
    tks = [t for t in ticks if ini <= t[0] < fim]
    if not sub:
        return None

    precos = [c[1] for c in sub] + [tr["entrada"], tr["saida"]]
    pl, ph = min(precos), max(precos)
    if ph - pl < 40:
        m = (ph + pl) / 2
        pl, ph = m - 20, m + 20
    pad = (ph - pl) * 0.06
    pl, ph = pl - pad, ph + pad

    fig, (ax, ax2) = plt.subplots(
        2, 1, figsize=(13 * ESC, 7.2 * ESC), dpi=DPI,
        gridspec_kw={"height_ratios": [4.4, 1.0], "hspace": 0.04})
    fig.patch.set_facecolor("#0a0a0c")
    ax.set_facecolor("#0a0a0c")

    # ───────────────────────── heatmap
    # O book cobre 5 niveis por lado. Na grade de 5 pts isso da ~10 precos
    # ativos por instante, num universo de 55. Preencher so a celula exata
    # deixa o heatmap esparso (medido: 1.575 de 11.000 celulas — 14%).
    #
    # SOLUCAO: cada celula pinta uma COLUNA de tempo, nao um ponto. O valor
    # de um nivel persiste ate o proximo snapshot que o altere (o book e
    # estado, nao fluxo). Isso e fiel ao dado: se o volume estava la, ele
    # continuava la. A alternativa — repetir so onde houve snapshot — some
    # com a liquidez parada, que e justamente a que interessa.
    nb_t = max(120, int(dur * 3))          # 3 colunas por segundo
    p_lo = round(pl / 5) * 5
    p_hi = round(ph / 5) * 5
    precos_grid = np.arange(p_lo, p_hi + 5, 5)
    idx_preco = {p: i for i, p in enumerate(precos_grid)}
    nb_p = len(precos_grid)

    gb = np.zeros((nb_p, nb_t))
    ga = np.zeros((nb_p, nb_t))
    vols = sorted(c[3] for c in sub) or [1]
    p95 = max(1.0, vols[int(len(vols) * 0.95)])

    # agrupa por instante para pintar o "estado" do book de cada segundo
    por_segundo = defaultdict(list)
    for t, p, lado, v in sub:
        ip = idx_preco.get(round(p / 5) * 5)
        if ip is None:
            continue
        por_segundo[int(t)].append((ip, lado, v))

    postos = 0
    for seg in sorted(por_segundo):
        it = int((seg - ini) / dur * (nb_t - 1)) if dur > 0 else 0
        if not (0 <= it < nb_t):
            continue
        for ip, lado, v in por_segundo[seg]:
            vn = 100.0 * min(1.0, np.log1p(v) / np.log1p(p95))
            if lado == 2:
                gb[ip, it] = max(gb[ip, it], vn)
            else:
                ga[ip, it] = max(ga[ip, it], vn)
            postos += 1

    # PERSISTENCIA: o book e ESTADO. Um nivel com 300 contratos as 10:00:05
    # continua com 300 as 10:00:06 se nenhum snapshot o alterou. Sem preencher
    # adiante, o heatmap mostra so os instantes de atualizacao e a liquidez
    # parada — a que segura o preco — desaparece do grafico.
    # Estendo cada coluna preenchida ate a proxima que tambem tenha dado.
    for grid in (gb, ga):
        for ip in range(nb_p):
            linha = grid[ip]
            preenchidas = np.flatnonzero(linha > 0)
            if len(preenchidas) < 2:
                continue
            for a, b in zip(preenchidas[:-1], preenchidas[1:]):
                if b - a > 1:
                    linha[a + 1:b] = linha[a]

    # O fundo ja e `ax.set_facecolor`; nao desenho retangulo por cima do
    # imshow (ele cobria as celulas e foi a causa do heatmap "sumido").
    for grid, cmap in ((gb, CMAP_BID), (ga, CMAP_ASK)):
        m = np.ma.masked_where(grid <= 0, grid)
        ax.imshow(m, aspect="auto", origin="lower", cmap=cmap,
                  extent=[0, dur, p_lo - 2.5, p_hi + 2.5], vmin=0, vmax=100,
                  interpolation="bilinear", zorder=1)
    ax.text(0.995, 0.015, f"{postos} células · {len(precos_grid)} preços",
            transform=ax.transAxes, ha="right", va="bottom",
            color="#546e7a", fontsize=6.3 * ESC, zorder=12)

    # ───────────────────────── referencias de D-1
    # Se o nivel esta fora da janela de preco, mostro uma seta na borda:
    # sumir com a referencia faz o operador achar que ela nao existe.
    if ref:
        for nivel, cor, rot, lw, ls in (
                (ref["poc"], "#42a5f5", "POC", 1.5, "-"),
                *[(h, "#ffb300", "HVN", 0.9, "--") for h in ref["hvn"]],
                *[(l, "#90a4ae", "LVN", 0.8, ":") for l in ref["lvn"]]):
            if pl <= nivel <= ph:
                ax.axhline(nivel, color=cor, lw=lw, ls=ls, alpha=0.85, zorder=5)
                ax.text(dur * 0.004, nivel, f" {rot} {nivel:.0f}", color=cor,
                        fontsize=(7.2 if rot == "POC" else 6.2) * ESC,
                        va="bottom", zorder=8)
            elif rot == "POC":
                acima = nivel > ph
                y = 0.985 if acima else 0.015
                ax.text(0.012, y, f"{rot} {nivel:.0f} {'↑' if acima else '↓'}",
                        transform=ax.transAxes, color=cor, fontsize=7.2 * ESC,
                        va="top" if acima else "bottom", weight="bold", zorder=12)

    # ───────────────────────── mid
    if len(tks) > 1:
        ax.plot([t[0] - ini for t in tks], [t[1] for t in tks],
                color="#ffffff", lw=1.0 * ESC, zorder=6, alpha=0.9)

    # ───────────────────────── stop / alvo
    risco = tr.get("risco_pts") or 0
    direc = tr["direcao"]
    if risco:
        stop = tr["entrada"] - direc * risco
        alvo = tr["entrada"] + direc * risco * (90 / 50 if tr.get("_alvo_sup") else 1)
        for y, cor, rot in ((stop, "#ef5350", "STOP"), (alvo, "#66bb6a", "ALVO")):
            dentro = pl <= y <= ph
            if dentro:
                ax.axhline(y, color=cor, lw=1.0, ls="--", alpha=0.5, zorder=5)
                ax.text(dur * 0.995, y, f"{rot} {y:.0f} ", color=cor,
                        fontsize=6.5 * ESC, va="center", ha="right", zorder=8)
            else:
                ac = "↑" if y > ph else "↓"
                ax.text(0.995, 0.985 if y > ph else 0.015,
                        f"{rot} {y:.0f} {ac}", transform=ax.transAxes,
                        color=cor, fontsize=6.5 * ESC, ha="right",
                        va="top" if y > ph else "bottom", zorder=12)

    # ───────────────────────── entrada / saida
    x_ent = t_ent - ini
    x_sai = tr["_t_sai"] - ini
    ganho = tr["pontos_liquidos"] > 0
    cor_res = "#2ed684" if ganho else "#ec4a52"

    ax.axvline(x_ent, color="#ffffff", lw=1.0, ls=":", alpha=0.7, zorder=7)
    sinal = "^" if direc > 0 else "v"
    ax.scatter([x_ent], [tr["entrada"]], marker=sinal, s=260 * ESC,
               c="#ffffff", edgecolors="#000000", linewidths=1.2, zorder=10)
    ax.annotate(f"ENTRADA {tr['entrada']:.0f}",
                xy=(x_ent, tr["entrada"]), xytext=(8, 14 if direc < 0 else -18),
                textcoords="offset points", color="#ffffff", fontsize=8.5 * ESC,
                weight="bold", zorder=11,
                bbox=dict(boxstyle="round,pad=0.25", fc="#000000", ec="#ffffff", alpha=0.75))

    ax.scatter([x_sai], [tr["saida"]], marker="o", s=190 * ESC,
               c=cor_res, edgecolors="#ffffff", linewidths=1.4, zorder=10)
    ax.annotate(f"SAÍDA {tr['saida']:.0f}",
                xy=(x_sai, tr["saida"]), xytext=(8, 14 if direc > 0 else -18),
                textcoords="offset points", color=cor_res, fontsize=8.5 * ESC,
                weight="bold", zorder=11,
                bbox=dict(boxstyle="round,pad=0.25", fc="#000000", ec=cor_res, alpha=0.75))

    # area do trade — alpha baixo: o retangulo nao pode esconder o heatmap,
    # que e a informacao principal. O contorno ja delimita a operacao.
    ax.add_patch(Rectangle((min(x_ent, x_sai), min(tr["entrada"], tr["saida"])),
                           max(abs(x_sai - x_ent), dur * 0.004),
                           max(abs(tr["saida"] - tr["entrada"]), (ph - pl) * 0.004),
                           facecolor=cor_res, alpha=0.07, zorder=4))

    ax.set_xlim(0, dur)
    ax.set_ylim(pl, ph)
    ax.tick_params(colors="#bdbdbd", labelsize=7.5 * ESC)
    ax.set_ylabel("preço (pontos)", color="#bdbdbd", fontsize=8.5 * ESC)
    ax.grid(color="#ffffff", alpha=0.06, lw=0.5, zorder=2)
    for s in ax.spines.values():
        s.set_color("#2a2a2e")
    ticks_x = np.linspace(0, dur, 7)
    ax.set_xticks(ticks_x)
    ax.set_xticklabels([f"{int(x - (t_ent - ini)):+d}s" if abs(x - (t_ent - ini)) > 1.5
                        else "entrada" for x in ticks_x], fontsize=7 * ESC)
    ax.axvline(t_ent - ini, color="#ffffff", lw=0.6, alpha=0.25, zorder=3)

    # ───────────────────────── agressao
    if tks:
        xs = [t[0] - ini for t in tks]
        cs = [t[2] for t in tks]
        vs = [t[3] for t in tks]
        vmax = max(max(cs, default=0), max(vs, default=0)) or 1
        w = dur / max(1, len(tks)) * 1.1
        ax2.bar(xs, [c / vmax for c in cs], width=w, color="#2ed684", alpha=0.9)
        ax2.bar(xs, [-v / vmax for v in vs], width=w, color="#ec4a52", alpha=0.9)
        ax2.axhline(0, color="#9e9e9e", lw=0.6, alpha=0.6)
        ax2.axvline(x_ent, color="#ffffff", lw=1.0, ls=":", alpha=0.7)
    ax2.set_xlim(0, dur)
    ax2.set_ylim(-1.06, 1.06)
    ax2.set_yticks([])
    ax2.tick_params(colors="#bdbdbd", labelsize=0)
    ax2.set_facecolor("#0a0a0c")
    for s in ax2.spines.values():
        s.set_color("#2a2a2e")
    ax2.set_xlabel("agressão por segundo · verde=compra · vermelho=venda",
                   color="#9e9e9e", fontsize=7.5 * ESC)
    ax2.set_xticks(ticks_x)
    ax2.set_xticklabels([], fontsize=0)

    # ───────────────────────── titulo e rodape
    dur_s = (tr["_t_sai"] - tr["_t_ent"])
    titulo = (f"{tr['sessao_id']} · trade #{tr['ordem_na_sessao']} · "
              f"{'COMPRA' if direc > 0 else 'VENDA'} · "
              f"{tr['pontos_liquidos']:+.1f} pts · "
              f"duração {dur_s:.0f}s · {tr['motivo'].split(':')[-1]}")
    fig.suptitle(titulo, color=cor_res, fontsize=11 * ESC, weight="bold", y=0.985)
    fig.text(0.5, 0.012,
             f"heatmap = liquidez do book (verde bid · vermelho ask · brilho = volume) · "
             f"linha branca = mid · ref. Volume Profile de D-1 (azul POC · amarelo HVN · cinza LVN)",
             ha="center", color="#757575", fontsize=6.6 * ESC)

    fig.savefig(destino, facecolor="#0a0a0c", bbox_inches="tight", pad_inches=0.25)
    plt.close(fig)
    return destino


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="16,17,18",
                    help="dois ultimos digitos dos dias (16,17,18)")
    ap.add_argument("--janela", type=float, default=30.0)
    ap.add_argument("--alvo-sup", action="store_true",
                    help="marca alvo como 90/50 do risco")
    a = ap.parse_args()

    dias = [f"2026-11-{d.strip().zfill(2)}" for d in a.dias.split(",")]
    trades = json.loads(Path(TRADES_JSON).read_text())["trades"]
    trades = [t for t in trades if t["sessao_id"] in dias
              and t.get("ts_entrada") and t.get("ts_saida")]
    if not trades:
        sys.exit("nenhum trade para os dias pedidos")

    SAIDA.mkdir(parents=True, exist_ok=True)
    cn = psycopg.connect(DSN, connect_timeout=10)
    cur = cn.cursor()

    # perfil de D-1 por dia (congelado)
    todos = sorted({t["sessao_id"] for t in trades})
    refs = {}
    for d in todos:
        idx = todos.index(d)
        if idx == 0:
            prev = (__import__("datetime").date.fromisoformat(d)
                    - timedelta(days=1)).isoformat()
        else:
            prev = todos[idx - 1]
        z = perfil_dia(cur, prev)
        refs[d] = z
        if z:
            print(f"  {d}: ref de {prev} -> POC={z['poc']:.0f} "
                  f"HVN={len(z['hvn'])} LVN={len(z['lvn'])}", flush=True)

    print(f"\ngerando {len(trades)} bookmaps (+-{a.janela:.0f}s)...", flush=True)
    feitos = 0
    for tr in trades:
        te = tr["ts_entrada"]
        ts_ent = __import__("datetime").datetime.fromisoformat(te)
        ts_sai = __import__("datetime").datetime.fromisoformat(tr["ts_saida"])
        tr["_t_ent"] = ts_ent.timestamp()
        tr["_t_sai"] = ts_sai.timestamp()
        tr["_alvo_sup"] = a.alvo_sup

        t0 = ts_ent - timedelta(seconds=a.janela + 2)
        # A saida pode estar MUITO depois da janela: trade de 73 s com +-30 s
        # terminava as 09:32:27 e o carregamento parava em 09:31:46. O book
        # ficava truncado justamente no trecho da saida.
        t1 = max(ts_sai, ts_ent) + timedelta(seconds=a.janela + 2)
        cells = carrega_book(cur, t0, t1)
        tks = carrega_tick(cur, t0, t1)
        if not cells:
            print(f"    #{tr['ordem_na_sessao']} {tr['sessao_id']}: SEM BOOK", flush=True)
            continue

        nome = (f"{tr['sessao_id'].replace('-','')}"
                f"_{tr['ordem_na_sessao']:02d}"
                f"_{'C' if tr['direcao'] > 0 else 'V'}"
                f"_{tr['pontos_liquidos']:+.0f}.png").replace("+", "p").replace("-", "m")
        r = desenha(tr, cells, tks, refs.get(tr["sessao_id"]), a.janela, SAIDA / nome)
        if r:
            feitos += 1
            print(f"    {nome}", flush=True)

    cn.close()
    print(f"\n{feitos} PNGs em {SAIDA}")


if __name__ == "__main__":
    main()
