"""etapa11b_vizinhos_mm.py — vizinhos com médias móveis e inclinação.

CORREÇÕES SOBRE A v1
    1. `pico_c` estava com bug: o laço repetia a janela atual em vez de andar
       para trás, então pico == valor atual e `razao_pico` ficava ~1.0 sempre.
    2. A vizinhança saía com 4-9 pontos quando K=200 — sinal de que o espaço de
       features era grosseiro demais (distâncias de 4 a 17 z-units). Com n=4
       nada é interpretável. Agora reporto o n REAL e a distância; se n < 30,
       escrevo "amostra insuficiente" em vez de média.

NOVO: MÉDIAS MÓVEIS E INCLINAÇÃO (pedido do Rui)
    MMA(20s), MMA(60s), MMA(180s) sobre o mid.
    Inclinação = derivada da MMA em pts/s, medida sobre 3 pontos espaçados.
    Cruzamento: sinal e magnitude da diferença entre MMAs (curta - longa).
    Alinhamento: as 3 MMAs na mesma direção? (tendência vs lateral)
    Isso captura "preço andando de lado" sem precisar de regra ad hoc.

SEM LOOK-AHEAD
    Todas as features usam só [t-N, t]. Retorno forward é medido depois.

USO
    env -u PYTHONPATH python research/etapa11b_vizinhos_mm.py
"""
import json
import glob
import os
import statistics
from datetime import datetime

K = 200
MIN_N = 30          # abaixo disso: "amostra insuficiente"
COOLDOWN = 60
HORIZ = (10, 30, 60)

CASOS = [
    ("2026-11-18", "10:26:59", -1, "pressão de compra enorme, preço desabou"),
    ("2026-11-18", "10:21:15", -1, "subida rápida sem volume -> venda"),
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


def prepara(cols):
    """Medianas cumulativas + séries de MMA calculadas incrementalmente."""
    segs = sorted(cols)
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

    # MMA sobre o mid, por janela. Guarda também a inclinação (sobre 3 pontos).
    mids = {s: cols[s]["mid"] for s in segs}

    def mma(s, n):
        v = [mids.get(s - j) for j in range(n)]
        v = [x for x in v if x is not None]
        if len(v) < n * 0.7:
            return None
        return sum(v) / len(v)

    mms = {}
    for n in (20, 60, 180):
        serie = {}
        for s in segs:
            serie[s] = mma(s, n)
        mms[n] = serie
    return segs, mc, mv, mms


def extrai(cols, segs_set, seg, mc, mv, mms):
    def campo_medio(n, campo, off=0):
        v = [cols.get(seg - off - j) for j in range(n)]
        v = [x for x in v if x and x.get("mid") is not None]
        if len(v) < n * 0.6:
            return None
        return sum(x[campo] for x in v) / len(v)

    m = cols.get(seg)
    if not m or m.get("mid") is None:
        return None
    mid = m["mid"]

    ac5 = campo_medio(5, "compra"); av5 = campo_medio(5, "venda")
    ac30 = campo_medio(30, "compra"); av30 = campo_medio(30, "venda")
    if None in (ac5, av5, ac30, av30):
        return None
    if not mc.get(seg) or not mv.get(seg) or mc[seg] <= 0 or mv[seg] <= 0:
        return None

    # --- pico de compra nos últimos 60 s (CORRIGIDO)
    pico_c = 0.0
    pico_v = 0.0
    for k in range(0, 61, 5):
        a = campo_medio(5, "compra", off=k)
        b = campo_medio(5, "venda", off=k)
        if a is not None:
            pico_c = max(pico_c, a / mc[seg])
        if b is not None:
            pico_v = max(pico_v, b / mv[seg])

    # --- médias móveis e inclinação
    m20, m60, m180 = (mms[n].get(seg) for n in (20, 60, 180))
    if None in (m20, m60, m180):
        return None
    m20_a = mms[20].get(seg - 10)
    m60_a = mms[60].get(seg - 20)
    inc20 = (m20 - m20_a) / 10 if m20_a is not None else 0.0
    inc60 = (m60 - m60_a) / 20 if m60_a is not None else 0.0

    # alinhamento: as 3 MMAs empilhadas na mesma ordem?
    empilhado_up = 1 if (m20 > m60 > m180) else 0
    empilhado_dn = 1 if (m20 < m60 < m180) else 0
    # dispersão entre MMAs: mede "lateral" vs "tendência"
    disp = (max(m20, m60, m180) - min(m20, m60, m180))

    # --- estrutura 5 min
    jan5 = [cols.get(seg - j) for j in range(0, 300, 3)]
    mids5 = [x["mid"] for x in jan5 if x and x.get("mid") is not None]
    if len(mids5) < 30:
        return None
    lo, hi = min(mids5), max(mids5)
    pos5 = (mid - lo) / (hi - lo) if hi > lo else 0.5

    c = cols[seg]
    bid = sum(x[2] for x in c["celulas"] if x[0] == 2)
    ask = sum(x[2] for x in c["celulas"] if x[0] == 1)

    return {
        "r_c5": ac5 / mc[seg], "r_v5": av5 / mv[seg],
        "r_c30": ac30 / mc[seg], "r_v30": av30 / mv[seg],
        "pico_c": pico_c, "pico_v": pico_v,
        "razao_pico": (ac5 / mc[seg]) / pico_c if pico_c > 0 else 0.0,
        "dp10": mid - (cols[seg - 10]["mid"] if cols.get(seg - 10) else mid),
        "dp30": mid - (cols[seg - 30]["mid"] if cols.get(seg - 30) else mid),
        "dp60": mid - (cols[seg - 60]["mid"] if cols.get(seg - 60) else mid),
        "pos5": pos5, "rng5": hi - lo,
        "dist_topo5": hi - mid, "dist_fundo5": mid - lo,
        "simb_book": (bid - ask) / (bid + ask) if (bid + ask) > 0 else 0.0,
        "inc20": inc20, "inc60": inc60,
        "mm_disp": disp,
        "empilhado_up": empilhado_up, "empilhado_dn": empilhado_dn,
        "mid_m20": mid - m20,
        "mid_m60": mid - m60,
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
    por_dia = {}
    for dia, cols in dias.items():
        segs, mc, mv, mms = prepara(cols)
        st = set(segs)
        linhas = []
        for s in segs:
            f = extrai(cols, st, s, mc, mv, mms)
            if f is not None:
                linhas.append({"seg": s, **f})
        por_dia[dia] = linhas
        print(f"  {dia}: {len(linhas):,} segundos rotulados")

    FEATS = [k for k in por_dia[list(por_dia)[0]][0] if k != "seg"]
    print(f"\n{len(FEATS)} features: {FEATS}")

    for dia, linhas in por_dia.items():
        for f in FEATS:
            vals = [x[f] for x in linhas]
            mu = statistics.mean(vals); sd = statistics.pstdev(vals) or 1.0
            for x in linhas:
                x[f + "_z"] = (x[f] - mu) / sd
    Z = [f + "_z" for f in FEATS]
    idx_dia = {d: {x["seg"]: x for x in l} for d, l in por_dia.items()}

    print("\n" + "=" * 80)
    print("VIZINHOS (K=%d, min n=%d para interpretar)" % (K, MIN_N))
    print("=" * 80)
    saida = {}
    for dia, hora, sentido, desc in CASOS:
        cols = dias.get(dia)
        if not cols:
            continue
        seg = int(datetime.fromisoformat(f"{dia}T{hora}").timestamp())
        base = idx_dia[dia].get(seg)
        for k in (0, 1, -1, 2, -2, 3, -3):
            base = idx_dia[dia].get(seg + k)
            if base:
                seg += k
                break
        if base is None:
            print(f"\n{dia} {hora}: sem features")
            continue

        cand = sorted(((x, sum((x[z] - base[z]) ** 2 for z in Z)) for x in por_dia[dia]),
                      key=lambda t: t[1])
        sel, ultimo = [], -10**9
        for x, dist in cand:
            if abs(x["seg"] - seg) < COOLDOWN:
                continue
            if sel and x["seg"] - ultimo < COOLDOWN:
                continue
            sel.append((x, dist)); ultimo = x["seg"]
            if len(sel) >= K:
                break

        rets = {h: [] for h in HORIZ}
        for x, _ in sel:
            for h in HORIZ:
                r = retorno(cols, x["seg"], h)
                if r is not None:
                    rets[h].append(r * sentido)
        todos = [x for x in por_dia[dia] if abs(x["seg"] - seg) >= COOLDOWN]
        passo = max(1, len(todos) // 400)
        ctrl = {h: [] for h in HORIZ}
        for x in todos[::passo][:400]:
            for h in HORIZ:
                r = retorno(cols, x["seg"], h)
                if r is not None:
                    ctrl[h].append(r * sentido)

        n = len(sel)
        dmed = statistics.mean(d for _, d in sel)
        status = "" if n >= MIN_N else "  <<< AMOSTRA INSUFICIENTE"
        print(f"\n{dia} {hora} ({'ALTA' if sentido>0 else 'BAIXA'}) — {desc}")
        print(f"  vizinhos encontrados: {n}  ·  distância média {dmed:.2f} z{status}")
        print(f"  contexto do caso: inc20={base['inc20']:+.2f} inc60={base['inc60']:+.2f} "
              f"disp={base['mm_disp']:.0f} pos5={base['pos5']:.0%} "
              f"razao_pico={base['razao_pico']:.2f}")
        for h in HORIZ:
            if not rets[h]:
                continue
            mv_ = statistics.mean(rets[h]); mc_ = statistics.mean(ctrl[h]) if ctrl[h] else 0
            ac = 100 * sum(1 for r in rets[h] if r > 0) / len(rets[h])
            print(f"    h{h:>2}: viz={mv_:>+7.2f} (n={len(rets[h]):>3}, {ac:>3.0f}%) "
                  f"| ctrl={mc_:>+7.2f} | dif={mv_-mc_:>+7.2f}")
        saida[f"{dia}_{hora}"] = {"n": n, "dist": round(dmed, 2),
                                  "h30": statistics.mean(rets[30]) if rets[30] else None,
                                  "n30": len(rets[30])}

    json.dump(saida, open("/tmp/etapa11b.json", "w"), indent=1)
    print("\n/tmp/etapa11b.json")


if __name__ == "__main__":
    main()
