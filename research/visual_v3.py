#!/usr/bin/env python3
"""visual_v3.py — radiografia visual dos eventos da Exaustão v2.

RODAR
    env -u PYTHONPATH ~/Projetos/quant-lab/.venv/bin/python \\
        research/visual_v3.py --dias 2026-11-23,2026-11-24,2026-11-25,2026-11-26

SAÍDA em research/visual_v3/
    top10_melhores_evento_<n>.png   janela ±60/+180 s de um evento bom
    top10_piores_evento_<n>.png     janela de um evento ruim
    panoramica_<dia>.png            dia inteiro: preço + VA + todos os disparos
    replay_<dia>/indice.json + bloco_XX.json   formato do Replay Electron
    eventos_<dia>.json              os eventos em formato de trade do replay
    MANIFEST.md                     inventário + números

O QUE ESTE SCRIPT NÃO FAZ
    Não reescreve detector. Importa `motor_v2_microestrutura` e usa
    `gatilho_exaustao` + `trava_espacial` exatamente como a v2/v3. Se o
    número não bate com o relatório, é bug daqui, não calibragem.

REGRAS DE LEGIBILIDADE (lição da skill trade-review-visuals)
    - heatmap mascarado na MAGNITUDE CRUA, nunca no array já normalizado
    - eixo com unidade e título que diz o que mostra
    - presença de célula verificada depois do recorte, não presumida
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import motor_v2_microestrutura as M       # noqa: E402

# `exporta_replay` faz `sys.exit` no import se WBL_RESEARCH_DSN não existir.
# `exporta_replay` faz `sys.exit` no import se WBL_RESEARCH_DSN faltar.
# CUIDADO: `os.environ.setdefault` NÃO resolve quando a variável existe VAZIA
# (export WBL_RESEARCH_DSN= deixa "" e setdefault não sobrescreve). Usar
# atribuição direta quando o valor atual é vazio.
if not os.environ.get("WBL_RESEARCH_DSN"):
    os.environ["WBL_RESEARCH_DSN"] = M.DSN
import exporta_replay as ER               # noqa: E402
import limpeza_gap as LG                  # noqa: E402

# Os eventos visuais vêm da RE-MEDIÇÃO LIMPA: qualquer evento cuja janela
# de medição cruze uma lacuna de coleta é descartado (ver `limpeza_gap.py`).
# Sem isso a radiografia mostraria "MFE +635" que é buraco, não mercado.

SAIDA = Path(__file__).resolve().parent / "visual_v3"
ALVO, STOP, HORIZONTE = 50.0, 25.0, 180     # 180 s: janela de MFE/MAE do pedido
CUSTO = 7.5

CMAP_BOOK = LinearSegmentedColormap.from_list(
    "book", ["#0d1117", "#12303f", "#1f6f8b", "#39a0c9", "#f2c14e"])


# ═══════════════════════════════════════════════════════ dados
def carrega_dia(cur, dia: str):
    tk = M.recorta_buraco(M.carrega_ticks(cur, dia), dia)
    bk = M.recorta_buraco(M.carrega_book(cur, dia), dia)
    return tk, bk


def eventos_dia(cur, dia: str):
    """Eventos da Exaustão v2, com MFE e MAE medidos nos 180 s seguintes."""
    tk, bk = carrega_dia(cur, dia)
    if tk.empty or bk.empty:
        return None
    pb = M.pivot_book(bk)
    s = M.monta_sensores(tk, pb)
    poc, vah, val = M.estruturas(tk)
    ev = M.trava_espacial(sorted(M.gatilho_exaustao(s), key=lambda x: x["ts"]))
    # UMA POSIÇÃO POR VEZ. `trava_espacial` só bloqueia por preço/tempo; sem
    # isto, 173 dos 255 eventos de 26/11 se sobrepunham (até 7 simultâneos).
    #
    # `horizonte_s=HORIZONTE` é OBRIGATÓRIO aqui. A primeira versão usava o
    # default do motor (240 s) enquanto este script mede a saída em 180 s. A
    # regra achava o trade aberto por 60 s a mais do que o exportador
    # registrava, e as entradas caíam nesse vão — medido: 166 sobreposições
    # sobrevivendo a uma função que deveria garantir zero.
    ev = M.uma_posicao_por_vez(ev, s, alvo=ALVO, stop=STOP,
                               horizonte_s=HORIZONTE)
    if not ev:
        return None
    # filtro de gap: evento com lacuna na janela de medição não é medível
    gaps = LG.detecta_gaps(s)
    _antes = len(ev)
    ev = [e for e in ev if LG.cruza_gap(gaps, e["ts"], LG.HORIZONTE_VALIDACAO) is None]
    if _antes != len(ev):
        print(f"  [gap] {_antes - len(ev)} eventos descartados; "
              f"{len(ev)} válidos", flush=True)
    if not ev:
        return None

    ts_arr = s.index
    mid = s["mid"].to_numpy()
    linhas = []
    for e in ev:
        i, lado = int(e["i"]), int(e["lado"])
        fim = ts_arr[i] + timedelta(seconds=HORIZONTE)
        i_fim = int(ts_arr.searchsorted(fim, side="right"))
        mov = (mid[i:i_fim] - mid[i]) * lado
        if not len(mov):
            continue
        mfe = float(mov.max())
        mae = float(mov.min())
        # resultado com a barreira da v2 (alvo +50 antes de stop −25)
        res, quando = "expirou", None
        ia = np.flatnonzero(mov >= ALVO)
        is_ = np.flatnonzero(mov <= -STOP)
        if len(ia) and (not len(is_) or ia[0] < is_[0]):
            res, quando = "alvo", int(ia[0])
        elif len(is_):
            res, quando = "stop", int(is_[0])
        linhas.append({"ts": ts_arr[i], "i": i, "lado": lado,
                       "mid": float(mid[i]), "mfe": mfe, "mae": mae,
                       "resultado": res, "barra": quando,
                       "dia": dia, "poc": poc, "vah": vah, "val": val})
    return {"s": s, "tick": tk, "book": bk, "eventos": linhas,
            "poc": poc, "vah": vah, "val": val}


# ═══════════════════════════════════════════════════════ heatmap
def heatmap(eixo, janela: pd.DataFrame, pmin: float, pmax: float):
    """DOM L2 — uma coluna por segundo, volume por preço.

    A máscara usa a magnitude CRUA (`g <= 0`), não o array normalizado.
    Mascarar depois de `clip(log1p/p99, 0, 1)` apaga o gráfico inteiro: quase
    toda célula fica < 1 e o resultado é um PNG em branco sem erro nenhum.
    """
    if janela.empty:
        eixo.text(0.5, 0.5, "sem book na janela", ha="center", va="center",
                  transform=eixo.transAxes, color="#888")
        return 0
    t0 = janela["ts"].min()
    segundos = sorted({int((t - t0).total_seconds()) for t in janela["ts"]})
    idx = {s: n for n, s in enumerate(segundos)}
    precos = np.arange(np.floor(pmin), np.ceil(pmax) + 1, 1.0)
    grade = np.zeros((len(precos), len(segundos)))
    for t, preco, vol in zip(janela["ts"], janela["preco"], janela["volume"]):
        c = idx[int((t - t0).total_seconds())]
        r = int(preco - precos[0])
        if 0 <= r < len(precos):
            grade[r, c] += vol or 0.0

    # máscara na magnitude CRUA — antes de qualquer normalização
    bruto = grade.copy()
    grade[grade <= 0] = np.nan
    vivos = int(np.isfinite(grade).sum())
    if vivos == 0:
        eixo.text(0.5, 0.5, "book sem volume na janela", ha="center",
                  va="center", transform=eixo.transAxes, color="#888")
        return 0

    p99 = np.nanpercentile(grade, 99)
    v = np.clip(np.log1p(grade) / np.log1p(max(p99, 1)), 0, 1)
    v[np.isnan(grade)] = np.nan           # só preserva a máscara da magnitude crua

    eixo.imshow(v, aspect="auto", origin="lower", cmap=CMAP_BOOK,
                extent=[0, len(segundos), precos[0], precos[-1]],
                interpolation="nearest")
    return vivos


# ═══════════════════════════════════════════════════════ evento
def plota_evento(dados, e, destino: Path, titulo: str):
    s = dados["s"]
    t0 = e["ts"] - timedelta(seconds=60)
    t1 = e["ts"] + timedelta(seconds=180)
    sub = s[(s.index >= t0) & (s.index <= t1)]
    if sub.empty:
        return False

    bk = dados["book"]
    jb = bk[(bk["ts"] >= t0) & (bk["ts"] <= t1)]
    pmin = min(sub["bid"].min(), sub["ask"].min()) - 10
    pmax = max(sub["bid"].max(), sub["ask"].max()) + 10

    fig = plt.figure(figsize=(15, 11))
    gs = fig.add_gridspec(3, 1, height_ratios=[3.1, 1.0, 1.0], hspace=0.30)
    ax = fig.add_subplot(gs[0])
    vivos = heatmap(ax, jb, pmin, pmax)

    seg = (sub.index - t0).total_seconds().to_numpy()
    ax.plot(seg, sub["mid"].to_numpy(), color="#ffffff", lw=1.3,
            label="mid", zorder=5)
    for nome, valor, cor in (("POC", e["poc"], "#f2c14e"),
                             ("VAH", e["vah"], "#7ee787"),
                             ("VAL", e["val"], "#7ee787")):
        ax.axhline(valor, color=cor, ls="--", lw=1.0, alpha=0.85,
                   label=f"{nome} {valor:,.0f}", zorder=4)

    t_ev = (e["ts"] - t0).total_seconds()
    ax.axvline(t_ev, color="#ff7b72", lw=1.8, ls=":", zorder=6)
    d = 1 if e["lado"] > 0 else -1
    cor = "#3fb950" if e["resultado"] == "alvo" else (
        "#f85149" if e["resultado"] == "stop" else "#8b949e")
    ax.scatter([t_ev], [e["mid"]], marker="^" if d > 0 else "v",
               s=230, color=cor, edgecolor="white", lw=1.4, zorder=7,
               label=f"entrada {'LONG' if d > 0 else 'SHORT'}")

    # trajetória MFE / MAE nos 180 s seguintes
    i0 = e["i"]
    i_fim = int(s.index.searchsorted(e["ts"] + timedelta(seconds=HORIZONTE)))
    traj = (s["mid"].to_numpy()[i0:i_fim] - e["mid"]) * d
    tsj = (s.index[i0:i_fim] - t0).total_seconds().to_numpy()
    ax.plot(tsj, e["mid"] + traj, color=cor, lw=0.9, alpha=0.55,
            label=f"trajetória (MFE {e['mfe']:+.1f})")
    ax.axhline(e["mid"] + d * ALVO, color="#3fb950", ls="-", lw=0.8, alpha=0.5)
    ax.axhline(e["mid"] - d * STOP, color="#f85149", ls="-", lw=0.8, alpha=0.5)

    ax.set_xlim(0, (t1 - t0).total_seconds())
    ax.set_ylim(pmin, pmax)
    ax.set_ylabel("preço (pts do WIN)", fontsize=10)
    ax.set_title(titulo, fontsize=12, pad=10)
    ax.legend(loc="upper left", fontsize=8, framealpha=0.25, ncol=3)
    ax.tick_params(labelsize=8)

    ax2 = fig.add_subplot(gs[1], sharex=ax)
    ax2.bar(seg, sub["vol_compra"].to_numpy(), width=1.0, color="#3fb950",
            alpha=0.8, label="compra")
    ax2.bar(seg, -sub["vol_venda"].to_numpy(), width=1.0, color="#f85149",
            alpha=0.8, label="venda")
    ax2.axvline(t_ev, color="#ff7b72", lw=1.5, ls=":")
    ax2.axhline(0, color="#555", lw=0.6)
    ax2.set_ylabel("volume/seg", fontsize=9)
    ax2.legend(fontsize=7, loc="upper left", framealpha=0.25)
    ax2.tick_params(labelsize=7)

    ax3 = fig.add_subplot(gs[2], sharex=ax)
    delta = (sub["vol_compra"].fillna(0) - sub["vol_venda"].fillna(0)).cumsum()
    ax3.plot(seg, delta.to_numpy(), color="#79c0ff", lw=1.2)
    ax3.axvline(t_ev, color="#ff7b72", lw=1.5, ls=":")
    ax3.axhline(0, color="#555", lw=0.6)
    ax3.set_ylabel("delta cumulativo\n(contratos)", fontsize=9)
    ax3.set_xlabel("segundos desde o início da janela", fontsize=9)
    ax3.tick_params(labelsize=7)

    nota = (f"book: {vivos:,} células com volume | "
            f"resultado: {e['resultado'].upper()} | MFE {e['mfe']:+.1f} / "
            f"MAE {e['mae']:+.1f} | alvo +{ALVO:.0f} stop −{STOP:.0f}")
    fig.text(0.5, 0.015, nota, ha="center", fontsize=8.5, color="#555")
    fig.savefig(destino, dpi=110, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return True


# ═══════════════════════════════════════════════════════ panorâmica
def plota_panoramica(dados, dia: str, destino: Path):
    s = dados["s"]
    evs = dados["eventos"]
    fig, ax = plt.subplots(figsize=(17, 8))

    seg = (s.index - s.index[0]).total_seconds().to_numpy()
    ax.plot(seg, s["mid"].to_numpy(), color="#222", lw=1.0, label="mid", zorder=3)
    ax.axhline(dados["poc"], color="#d29922", ls="--", lw=1.1,
               label=f"POC {dados['poc']:,.0f}")
    ax.axhline(dados["vah"], color="#2da44e", ls="--", lw=1.1,
               label=f"VAH {dados['vah']:,.0f}")
    ax.axhline(dados["val"], color="#2da44e", ls="--", lw=1.1,
               label=f"VAL {dados['val']:,.0f}")

    cores = {"alvo": "#2da44e", "stop": "#d1242f", "expirou": "#8b949e"}
    for res in ("alvo", "stop", "expirou"):
        g = [e for e in evs if e["resultado"] == res]
        if not g:
            continue
        xs = [(e["ts"] - s.index[0]).total_seconds() for e in g]
        ys = [e["mid"] for e in g]
        ax.scatter(xs, ys, s=42, color=cores[res], edgecolor="white", lw=0.5,
                   zorder=5, label=f"{res} (n={len(g)})")

    ax.set_xlabel("segundos desde o início do pregão", fontsize=10)
    ax.set_ylabel("preço (pts do WIN)", fontsize=10)
    ax.set_title(f"{dia} — Exaustão v2: {len(evs)} disparos sobre a Value Area "
                 f"(verde=alvo, vermelho=stop, cinza=expirou)", fontsize=12)
    ax.legend(fontsize=9, loc="best", framealpha=0.9)
    ax.grid(alpha=0.25)

    # eixo secundário com o horário real
    ax2 = ax.twiny()
    ax2.set_xlim(ax.get_xlim())
    n_marcas = 9
    marcas = np.linspace(0, seg[-1] if len(seg) else 1, n_marcas)
    ax2.set_xticks(marcas)
    ax2.set_xticklabels(
        [(s.index[0] + timedelta(seconds=float(m))).strftime("%H:%M")
         for m in marcas], fontsize=8)
    ax2.set_xlabel("horário", fontsize=9)

    fig.tight_layout()
    fig.savefig(destino, dpi=105, bbox_inches="tight", facecolor="white")
    plt.close(fig)


# ═══════════════════════════════════════════════════════ replay
def exporta_replay_dia(dia: str, eventos: list, raiz: Path,
                       precos: pd.DataFrame | None = None):
    """Formato do Replay Electron: indice.json + bloco_XX.json.

    Reaproveita `exporta_replay.colunas()` — a MESMA função que gerou os
    replays auditados. Reescrever o heatmap seria criar uma segunda verdade.

    Os eventos da Exaustão são convertidos para o formato de `trade` do
    replay (`ts_entrada`, `entrada`, `saida`, `direcao`, `pontos_liquidos`),
    com o preço reancorado no mid real da coluna exportada — o mesmo cuidado
    do `exporta_replay.py` (o a9h2 original tinha mid bugado).
    """
    pasta = raiz / dia.replace("-", "")
    pasta.mkdir(parents=True, exist_ok=True)
    cur = M.conecta().cursor()


    base = datetime.fromisoformat(dia)
    blocos, n = [], 0
    t_ini = base.replace(hour=9, minute=0)
    t_fim = base.replace(hour=17, minute=0)
    while t_ini < t_fim:
        t1 = min(t_ini + timedelta(minutes=30), t_fim)
        cols = ER.colunas(cur, t_ini, t1)
        if cols:
            nome = f"bloco_{n:02d}.json"
            (pasta / nome).write_text(json.dumps(cols, separators=(",", ":")))
            cel = [c[1] for k in cols for c in k["celulas"]]
            blocos.append({
                "arquivo": nome, "inicio": t_ini.isoformat(),
                "fim": t1.isoformat(),
                "label": f"{t_ini:%H:%M}–{t1:%H:%M}",
                "colunas": len(cols),
                "celulas": sum(len(k["celulas"]) for k in cols),
                "precoMin": min(cel) if cel else 0,
                "precoMax": max(cel) if cel else 0,
                "kb": round((pasta / nome).stat().st_size / 1024),
            })
            print(f"    {dia} {t_ini:%H:%M}–{t1:%H:%M}: {len(cols)} col · "
                  f"{blocos[-1]['kb']} KB", flush=True)
            n += 1
        t_ini = t1

    # mid real por segundo, para reancorar entrada e saída
    mids = {}
    for b in blocos:
        for c in json.loads((pasta / b["arquivo"]).read_text()):
            if c.get("mid") is not None:
                mids[int(c["ts"])] = float(c["mid"])

    def mid_em(ts: pd.Timestamp):
        seg = int(ts.timestamp())
        for k in (seg, seg - 1, seg + 1):
            if k in mids:
                return mids[k]
        return None

    # ORÇAMENTO DE ERRO: `entrada` tem de ser o MESMO preço que o heatmap pinta.
    #
    # MEDIDO (26/11, 255 eventos): 60 deles (24%) tinham a caixa flutuando mais
    # de 2 pts acima da linha do book, com desvios de até 75 pts (#189: entrada
    # 174.582,5 contra mid da coluna 174.507,5).
    #
    # Causa: `entrada` vinha do sensor de pesquisa (`s["mid"]`), que é
    # `avg((bid+ask)/2)` sobre TODOS os ticks do segundo. A coluna exportada
    # traz o mid do SNAPSHOT de book escolhido naquele segundo. Mesmo instante,
    # preços diferentes — e o canvas desenha o segundo, não o primeiro. A caixa
    # ficava desalinhada de tudo: heatmap, linha de preço e Volume Profile.
    #
    # Correção: a caixa ancora no mid da coluna. O preço do sensor fica como
    # referência de auditoria, não como geometria.

    trades = []
    nao_anc = 0
    for n_, e in enumerate(eventos, 1):
        me = mid_em(e["ts"])
        if me is None:
            nao_anc += 1
            continue
        d = 1 if e["lado"] > 0 else -1
        if e["resultado"] == "alvo":
            ts_sai = e["ts"] + timedelta(seconds=int(e["barra"] or 0))
            pts = ALVO
        elif e["resultado"] == "stop":
            ts_sai = e["ts"] + timedelta(seconds=int(e["barra"] or 0))
            pts = -STOP
        else:
            ts_sai = e["ts"] + timedelta(seconds=HORIZONTE)
            pts = round(e["mfe"] if e["mfe"] > 0 else 0.0, 1)
        # `barra` é ÍNDICE de posição no array de movimentos, não segundos.
        #
        # MEDIDO: `barra=9` num trade de 0,9 s. O `timedelta(seconds=barra)`
        # somava 9 SEGUNDOS e o replay mostrava trades de 9, 6, 11 s onde a
        # barreira fechou em menos de 1 s. Como os `ts_saida` inflados
        # passavam por cima das entradas seguintes, o replay exibia 166
        # sobreposições mesmo com a regra de uma posição ativa.
        #
        # O instante real é `s.index[i + barra]`.
        if (e["resultado"] in ("alvo", "stop") and e["barra"] is not None
                and precos is not None):
            ts_sai = precos.index[int(e["i"]) + int(e["barra"])]
        ms = mid_em(ts_sai)
        if ms is None:
            ms = me + d * pts
        # SAÍDA = PREÇO DA BARREIRA, não o mid do timestamp.
        #
        # `mid_em(ts_sai)` devolve o mid do SEGUNDO da saída, e o preço andou
        # dentro dele. Medido nos 255 eventos de 26/11: `pontos_liquidos` ia de
        # -482 a +554 quando a barreira é +50/-25, e 31% passavam de +51. Um
        # gráfico com operação de +252 num alvo de 50 é mentira sobre a regra.
        #
        # A barreira decidiu por um preço exato: entrada + direção × pts. É ele
        # que vai para o desenho; o mid do segundo fica só como conferência.
        saida_barreira = me + d * pts
        trades.append({
            "sessao_id": dia, "ordem_na_sessao": n_,
            "ts_entrada": e["ts"].isoformat(),
            "ts_saida": ts_sai.isoformat(),
            "entrada": round(me, 1), "saida": round(saida_barreira, 1),
            "direcao": d, "resultado": e["resultado"],
            # `motivo` e `risco_pts` são OBRIGATÓRIOS no contrato `TradeA9` de
            # `app/src/componentes/Replay.tipos.ts`. A primeira versão não os
            # gerava e o replay estourava com
            #   "Cannot read properties of undefined (reading 'split')"
            # em `ReplayTrade.tsx:240` (`t.motivo.split(':')`). O componente
            # está certo em exigir; quem estava errado era o exportador.
            "motivo": (f"exaustao:{e['resultado']}" if e["resultado"] != "expirou"
                       else "exaustao:expirado"),
            "risco_pts": STOP,
            "mfe": round(e["mfe"], 1), "mae": round(e["mae"], 1),
            "pontos_liquidos": round(pts, 1),
            "reancorado": True, "origem": "exaustao_v2",
        })

    perfil = ER.perfil(cur, dia)
    dev = ER.perfil_dev(cur, dia, base.replace(hour=9), t_fim, passo_s=30)
    indice = {
        "dia": dia, "symbol": getattr(ER, "SYM", "WINZ26"),
        "gerado": datetime.now().isoformat(timespec="seconds"),
        "refDia": perfil, "perfilDev": dev,
        "blocos": blocos, "trades": trades,
        "origem": "exaustao_v2 (research/visual_v3.py)",
    }
    (pasta / "indice.json").write_text(json.dumps(indice, indent=1))
    print(f"    -> {pasta}/indice.json  ({len(blocos)} blocos, "
          f"{len(trades)} eventos, {nao_anc} sem âncora)", flush=True)
    return pasta


# ═══════════════════════════════════════════════════════ main
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", default="2026-11-23,2026-11-24,2026-11-25,2026-11-26")
    ap.add_argument("--replay-dia", default="2026-11-26")
    ap.add_argument("--top", type=int, default=10)
    a = ap.parse_args()
    dias = [d.strip() for d in a.dias.split(",") if d.strip()]
    SAIDA.mkdir(parents=True, exist_ok=True)

    cur = M.conecta().cursor()
    por_dia, todos = {}, []
    for dia in dias:
        print(f"\n{dia}: carregando…", flush=True)
        d = eventos_dia(cur, dia)
        if d is None:
            print("  sem eventos/dados")
            continue
        por_dia[dia] = d
        todos += d["eventos"]
        n = {k: sum(1 for e in d["eventos"] if e["resultado"] == k)
             for k in ("alvo", "stop", "expirou")}
        print(f"  {len(d['eventos'])} eventos · alvo {n['alvo']} · "
              f"stop {n['stop']} · expirou {n['expirou']}")

    if not todos:
        print("\nnada a visualizar")
        return 1

    # ── top/bottom
    melhores = sorted(todos, key=lambda e: -e["mfe"])[:a.top]
    piores = [e for e in todos if e["resultado"] == "stop"]
    piores = sorted(piores, key=lambda e: e["mae"])[:a.top]

    gerados = []
    for rot, lista in (("melhor", melhores), ("pior", piores)):
        for n_, e in enumerate(lista, 1):
            nome = f"top10_{rot}s_evento_{n_:02d}_{e['dia'][-5:].replace('-','')}"
            destino = SAIDA / f"{nome}.png"
            titulo = (f"{rot.upper()} #{n_} — {e['ts']:%d/%m %H:%M:%S}  "
                      f"{'LONG' if e['lado'] > 0 else 'SHORT'}  "
                      f"MFE {e['mfe']:+.1f} / MAE {e['mae']:+.1f}  "
                      f"({e['resultado']})")
            if plota_evento(por_dia[e["dia"]], e, destino, titulo):
                gerados.append(destino)
                print(f"  {destino.name}", flush=True)

    # ── panorâmicas
    for dia, d in por_dia.items():
        destino = SAIDA / f"panoramica_{dia.replace('-', '')}.png"
        plota_panoramica(d, dia, destino)
        gerados.append(destino)
        print(f"  {destino.name}", flush=True)

    # ── replay
    print(f"\nexportando replay de {a.replay_dia}…", flush=True)
    if a.replay_dia in por_dia:
        pasta_rep = exporta_replay_dia(a.replay_dia, por_dia[a.replay_dia]["eventos"],
                                       SAIDA / "replay",
                                       precos=por_dia[a.replay_dia]["s"])
        gerados.append(pasta_rep / "indice.json")
    else:
        pasta_rep = None
        print(f"  {a.replay_dia} não tem eventos — replay pulado")

    # ── manifest
    tot = len(todos)
    res = {k: sum(1 for e in todos if e["resultado"] == k)
           for k in ("alvo", "stop", "expirou")}
    linhas = [
        "# Radiografia visual — Exaustão v2",
        "",
        f"gerado: {datetime.now():%Y-%m-%d %H:%M:%S}",
        f"dias: {', '.join(por_dia)}",
        "",
        "## Eventos",
        "",
        f"- total: **{tot}**",
        f"- atingiu alvo +50: **{res['alvo']}** ({100*res['alvo']/tot:.1f}%)",
        f"- bateu stop −25: **{res['stop']}** ({100*res['stop']/tot:.1f}%)",
        f"- expirou em 180 s: **{res['expirou']}** ({100*res['expirou']/tot:.1f}%)",
        "",
        "## Por dia",
        "",
        "| dia | eventos | alvo | stop | expirou | POC | VAH | VAL |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for dia, d in por_dia.items():
        n = {k: sum(1 for e in d["eventos"] if e["resultado"] == k)
             for k in ("alvo", "stop", "expirou")}
        linhas.append(f"| {dia} | {len(d['eventos'])} | {n['alvo']} | "
                      f"{n['stop']} | {n['expirou']} | {d['poc']:,.0f} | "
                      f"{d['vah']:,.0f} | {d['val']:,.0f} |")
    linhas += ["", "## Arquivos", "", f"- eventos PNG: {len(gerados) - len(por_dia) - (1 if pasta_rep else 0)}",
               f"- panorâmicas: {len(por_dia)}",
               f"- replay: {'sim — ' + str(pasta_rep) if pasta_rep else 'não'}", ""]
    (SAIDA / "MANIFEST.md").write_text("\n".join(linhas))
    print(f"\n{SAIDA}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
