"""etapa11_vizinhos.py — o padrão do Rui existe fora dos 9 casos?

POR QUE ESTE SCRIPT EXISTE
    Testar nos 59 trades do A9 não funciona: são poucos e enviesados (só onde o
    A9 decidiu entrar). O dado real são 44.786 segundos com book E tick.

    Estratégia: rotular TODOS os segundos com features de contexto (estrutura +
    fluxo + ritmo), achar os vizinhos mais próximos dos 9 casos que o Rui marcou
    à mão, e medir o retorno forward DESSE VIZINHANÇA contra o controle do dia.

    Se os vizinhos se comportarem como o Rui previu, o padrão é real e tem
    amostra. Se não, não existe — e isso é resposta.

SEM LOOK-AHEAD
    Toda feature usa só segundos [t-N, t]. O retorno forward é medido depois e
    é o único coisa que olha o futuro — e nunca alimenta a seleção de vizinhos.

DEFINIÇÃO DOS VIZINHOS
    Normalização: z-score por dia, por feature (para o dia 18 não dominar).
    Distância: euclidiana em espaço padronizado.
    k = 200 vizinhos mais próximos de CADA caso marcado, com cooldown de 60 s
    entre vizinhos para não pegar o mesmo evento 200 vezes.

    Se os 9 casos gerarem vizinhanças que se sobrepõem, isso já é sinal — o
    contexto se repete.

USO
    env -u PYTHONPATH python research/etapa11_vizinhos.py
"""
import json
import glob
import os
import statistics
from datetime import datetime
from math import sqrt

K = 200
COOLDOWN = 60
HORIZ = (10, 30, 60)
CUSTOS = (7.6, 15.0, 22.6)

# casos marcados pelo Rui (dia, hora, direção esperada)
CASOS = [
    ("2026-11-18", "10:26:59", -1, "pressão de compra enorme, preço desabou"),
    ("2026-11-18", "10:21:15", -1, "subida rápida sem volume -> venda"),
    ("2026-11-18", "10:19:19", -1, "pressão de compra, caiu, retorno em HVN"),
    ("2026-11-17", "10:35:35", -1, "barra de compra, preço parado, depois queda"),
    ("2026-11-17", "11:01:42", -1, "barra fortíssima compra, preço desceu"),
    ("2026-11-16", "11:04:00", -1, "op #17 lucrativa: barra compra sem subir"),
    ("2026-11-17", "10:02:52", -1, "agressão compra, preço caiu"),
    ("2026-11-18", "12:31:34", 1, "barra forte compra, preço voltou à faixa"),
    ("2026-11-18", "12:33:58", -1, "super agressão compra, preço caiu"),
]


def carrega():
    dias = {}
    for p in sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "app",
                                           "data", "replay", "2026111*", "indice.json"))):
        d = os.path.dirname(p)
        idx = json.load(open(p))
        cols = {}
        for b in idx["blocos"]:
            try:
                for c in json.load(open(os.path.join(d, b["arquivo"]))):
                    if c.get("mid") is not None:
                        cols[int(c["ts"])] = c
            except Exception:
                pass
        if len(cols) > 500:
            dias[idx["dia"]] = cols
    return dias


def mediana_cum(cols, segs):
    """Mediana cumulativa (só passado) de compra e venda por segundo."""
    mc, mv = {}, {}
    ch, vh = [], []
    atual = 0
    a = b = None
    for s in segs:
        c = cols[s]
        ch.append(c["compra"]); vh.append(c["venda"])
        if s - atual >= 60 and len(ch) > 120:
            a, b = statistics.median(ch), statistics.median(vh)
            atual = s
        mc[s], mv[s] = a, b
    return mc, mv


def extrai(cols, segs, seg, mc, mv):
    """Features de contexto no segundo `seg`, usando só [seg-N, seg]."""
    def soma_campo(n, campo):
        v = [cols.get(seg - j) for j in range(n)]
        v = [x for x in v if x and x.get("mid") is not None]
        if len(v) < n * 0.6:
            return None
        return sum(x[campo] for x in v) / len(v)

    def mid_em(off):
        for j in range(0, 4):
            x = cols.get(seg - off + j) if off > 0 else cols.get(seg + j)
            if x and x.get("mid") is not None:
                return x["mid"]
        return None

    m = mid_em(0)
    if m is None:
        return None

    ac5 = soma_campo(5, "compra"); av5 = soma_campo(5, "venda")
    ac30 = soma_campo(30, "compra"); av30 = soma_campo(30, "venda")
    if None in (ac5, av5, ac30, av30):
        return None
    if not mc.get(seg) or not mv.get(seg) or mc[seg] <= 0 or mv[seg] <= 0:
        return None

    m10 = mid_em(10); m30 = mid_em(30); m60 = mid_em(60)
    if None in (m10, m30, m60):
        return None

    # pico de agressão de compra nos últimos 60 s (janela de 5 s)
    pico_c = 0.0
    for k in range(0, 60, 5):
        a = soma_campo(5, "compra")
        if k:
            v = [cols.get(seg - k - j) for j in range(5)]
            v = [x for x in v if x and x.get("mid") is not None]
            if len(v) < 3:
                continue
            a = sum(x["compra"] for x in v) / len(v)
        if a is not None:
            pico_c = max(pico_c, a / mc[seg])

    # estrutura: posição no range dos últimos 5 min
    jan5 = [cols.get(seg - j) for j in range(0, 300, 3)]
    mids5 = [x["mid"] for x in jan5 if x and x.get("mid") is not None]
    if len(mids5) < 30:
        return None
    lo, hi = min(mids5), max(mids5)
    pos5 = (m - lo) / (hi - lo) if hi > lo else 0.5

    # liquidez do book nos lados
    c = cols[seg]
    bid = sum(x[2] for x in c["celulas"] if x[0] == 2)
    ask = sum(x[2] for x in c["celulas"] if x[0] == 1)

    return {
        "r_c5": ac5 / mc[seg],
        "r_v5": av5 / mv[seg],
        "r_c30": ac30 / mc[seg],
        "r_v30": av30 / mv[seg],
        "pico_c": pico_c,
        "razao_pico": (ac5 / mc[seg]) / pico_c if pico_c > 0 else 0.0,
        "dp10": m - m10,
        "dp30": m - m30,
        "dp60": m - m60,
        "pos5": pos5,
        "dist_topo5": hi - m,
        "dist_fundo5": m - lo,
        "simb_book": (bid - ask) / (bid + ask) if (bid + ask) > 0 else 0.0,
        "rng5": hi - lo,
    }


def retorno(cols, seg, h):
    m0 = m1 = None
    for j in range(6):
        if seg + j in cols and cols[seg + j].get("mid") is not None:
            m0 = cols[seg + j]["mid"]; break
    for j in range(6):
        if seg + h - j in cols and cols[seg + h - j].get("mid") is not None:
            m1 = cols[seg + h - j]["mid"]; break
    if m0 is None or m1 is None:
        return None
    return m1 - m0


def main():
    dias = carrega()
    print(f"dias: {list(dias)}")

    # ---- extrai features de TODOS os segundos
    por_dia = {}
    for dia, cols in dias.items():
        segs = sorted(cols)
        mc, mv = mediana_cum(cols, segs)
        linhas = []
        for s in segs:
            f = extrai(cols, set(segs), s, mc, mv)
            if f is None:
                continue
            linhas.append({"seg": s, **f})
        por_dia[dia] = linhas
        print(f"  {dia}: {len(linhas):,} segundos rotulados")

    FEATS = [k for k in por_dia[list(por_dia)[0]][0] if k != "seg"]
    print(f"\nfeatures: {len(FEATS)} -> {FEATS}")

    # ---- normaliza por dia (z-score)
    for dia, linhas in por_dia.items():
        for f in FEATS:
            vals = [x[f] for x in linhas]
            mu = statistics.mean(vals)
            sd = statistics.pstdev(vals) or 1.0
            for x in linhas:
                x[f + "_z"] = (x[f] - mu) / sd

    Z = [f + "_z" for f in FEATS]
    idx_por_dia = {d: {x["seg"]: x for x in l} for d, l in por_dia.items()}

    # ---- para cada caso, os K vizinhos
    print("\n" + "=" * 78)
    print("VIZINHOS DE CADA CASO MARCADO")
    print("=" * 78)
    res = {}
    for dia, hora, sentido, desc in CASOS:
        cols = dias.get(dia)
        if not cols:
            continue
        seg = int(datetime.fromisoformat(f"{dia}T{hora}").timestamp())
        base = idx_por_dia[dia].get(seg)
        if base is None:
            # tenta ±2 s
            for k in (1, -1, 2, -2):
                base = idx_por_dia[dia].get(seg + k)
                if base:
                    seg += k
                    break
        if base is None:
            print(f"\n{dia} {hora}: sem features no instante")
            continue

        cand = [(x, sum((x[z] - base[z]) ** 2 for z in Z)) for x in por_dia[dia]]
        cand.sort(key=lambda t: t[1])
        sel = []
        ultimo = -10**9
        for x, dist in cand:
            if abs(x["seg"] - seg) < COOLDOWN:
                continue
            if sel and x["seg"] - ultimo < COOLDOWN:
                continue
            sel.append((x, dist))
            ultimo = x["seg"]
            if len(sel) >= K:
                break

        rets = {h: [] for h in HORIZ}
        for x, _ in sel:
            for h in HORIZ:
                r = retorno(cols, x["seg"], h)
                if r is not None:
                    rets[h].append(r * sentido)

        # controle: 400 segundos aleatórios do mesmo dia
        todos = [x for x in por_dia[dia] if abs(x["seg"] - seg) >= COOLDOWN]
        passo = max(1, len(todos) // 400)
        ctrl = {h: [] for h in HORIZ}
        for x in todos[::passo][:400]:
            for h in HORIZ:
                r = retorno(cols, x["seg"], h)
                if r is not None:
                    ctrl[h].append(r * sentido)

        print(f"\n{dia} {hora} (aposta {'ALTA' if sentido>0 else 'BAIXA'}) — {desc}")
        print(f"  distância média dos {len(sel)} vizinhos: {statistics.mean(d for _, d in sel):.2f} (z-units)")
        for h in HORIZ:
            if not rets[h]:
                continue
            mv_ = statistics.mean(rets[h])
            mc_ = statistics.mean(ctrl[h]) if ctrl[h] else 0
            acerto = 100 * sum(1 for r in rets[h] if r > 0) / len(rets[h])
            print(f"    h{h:>2}: vizinhos={mv_:>+7.2f} pts (n={len(rets[h])}, "
                  f"acerto {acerto:>2.0f}%) | controle={mc_:>+7.2f} | dif={mv_-mc_:>+7.2f}")
        res[f"{dia}_{hora}"] = {"n": len(sel),
                                "h30": statistics.mean(rets[30]) if rets[30] else None}

    json.dump(res, open("/tmp/etapa11.json", "w"), indent=1)
    print("\n/tmp/etapa11.json")


if __name__ == "__main__":
    main()
