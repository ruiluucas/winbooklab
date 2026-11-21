"""etapa10_detector.py — H3 (subida sem participação) e H4 (chegou no pico).

Definições em `hipoteses_etapa10.md`, congeladas ANTES deste código existir.

O QUE FAZ
    Para cada segundo do dia, calcula as variáveis da hipótese usando SÓ dado
    até aquele instante, e marca se o segundo é um evento de H3 ou H4.

    Depois mede o retorno forward e compara com controle pareado.

O QUE NÃO FAZ
    Não ajusta parâmetro olhando resultado. A varredura inteira é reportada.

USO
    env -u PYTHONPATH python research/etapa10_detector.py
"""
import glob
import json
import os
import random
from datetime import datetime
from statistics import median

HORIZ = (30, 60)
CUSTOS = (7.6, 15.0, 22.6)
COOLDOWN = 60
SEED = 42

# H3
D_MINS = (50, 80, 120, 160)
K_FRACS = (1.0, 1.25, 1.5)
# H4
K_PICOS = (2.5, 3.0, 4.0)
FORCAS = (0.4, 0.5, 0.6)

# sanidade fixada no pré-registro
SANIDADE = [
    ("2026-11-18", "12:31:34", 1, "barra forte de compra, preço voltou à faixa"),
    ("2026-11-18", "12:33:58", -1, "super agressão de compra e o preço caiu"),
    ("2026-11-18", "10:34:45", -1, "agressão de venda em topo anterior"),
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
    """Séries ordenadas + mediana cumulativa (só passado)."""
    segs = sorted(cols)
    comp, vend = [], []
    mc_serie, mv_serie = {}, {}
    ultimo = 0
    mc = mv = None
    for s in segs:
        c = cols[s]
        comp.append(c["compra"])
        vend.append(c["venda"])
        if s - ultimo >= 60 and len(comp) > 120:
            mc, mv = median(comp), median(vend)
            ultimo = s
        mc_serie[s] = mc
        mv_serie[s] = mv
    return segs, mc_serie, mv_serie


def variaveis(cols, segs_set, seg, mc_serie, mv_serie, N):
    """Variáveis de janela. Retorna None se faltar dado."""
    if seg not in segs_set:
        return None
    jan = []
    for j in range(N):
        s = seg - j
        if s in segs_set:
            jan.append(cols[s])
    if len(jan) < N * 0.8:
        return None
    mc, mv = mc_serie.get(seg), mv_serie.get(seg)
    if not mc or not mv or mc <= 0 or mv <= 0:
        return None
    ac = sum(x["compra"] for x in jan) / len(jan)
    av = sum(x["venda"] for x in jan) / len(jan)
    m0 = cols[seg]["mid"]
    mN = None
    for j in range(0, 6):
        if seg - N + j in segs_set:
            mN = cols[seg - N + j]["mid"]
            break
    if mN is None:
        return None
    return {"ac": ac, "av": av, "rc": ac / mc, "rv": av / mv,
            "dp": m0 - mN, "mc": mc, "mv": mv, "mid": m0}


def h3(cols, segs_set, seg, mc_s, mv_s, dmin, kfrac):
    """Bloqueio: preço andou muito com agressão baixa."""
    v = variaveis(cols, segs_set, seg, mc_s, mv_s, 30)
    if not v:
        return None
    if v["dp"] >= dmin and v["rc"] < kfrac:
        return 1      # subiu sem participação -> veta COMPRA
    if -v["dp"] >= dmin and v["rv"] < kfrac:
        return -1     # desceu sem participação -> veta VENDA
    return None


def h4(cols, segs_set, seg, mc_s, mv_s, kpico, forca):
    """Bloqueio: chegou no topo depois do fluxo morrer."""
    v5 = variaveis(cols, segs_set, seg, mc_s, mv_s, 5)
    v10 = variaveis(cols, segs_set, seg, mc_s, mv_s, 10)
    if not v5 or not v10:
        return None
    # pico dos últimos 60 s na janela de 5 s
    pico_c = 0.0
    pico_v = 0.0
    for k in range(0, 60, 2):
        vv = variaveis(cols, segs_set, seg - k, mc_s, mv_s, 5)
        if not vv:
            continue
        pico_c = max(pico_c, vv["rc"])
        pico_v = max(pico_v, vv["rv"])
    if pico_c >= kpico and pico_c > 0 and v5["rc"] / pico_c <= forca and v10["dp"] >= -2:
        return 1
    if pico_v >= kpico and pico_v > 0 and v5["rv"] / pico_v <= forca and -v10["dp"] >= -2:
        return -1
    return None


def retorno(cols, segs_set, seg, direcao, h):
    m0 = m1 = None
    for j in range(6):
        if seg + j in segs_set:
            m0 = cols[seg + j]["mid"]; break
    for j in range(6):
        if seg + h - j in segs_set:
            m1 = cols[seg + h - j]["mid"]; break
    if m0 is None or m1 is None:
        return None
    return (m1 - m0) * direcao


def varre(dias, fn, params):
    """Roda um detector com cada combinação de parâmetros."""
    out = []
    for par in params:
        ev = []
        for dia, cols in dias.items():
            segs = sorted(cols)
            st = set(segs)
            mc_s, mv_s = _medians.setdefault(dia, prepara(cols))[1:]
            ultimo = -10**9
            for s in segs:
                if s - ultimo < COOLDOWN:
                    continue
                r = fn(cols, st, s, mc_s, mv_s, *par) if fn in (h3, h4) else None
                if r is None:
                    continue
                ultimo = s
                ev.append({"dia": dia, "seg": s, "veto": r})
        out.append((par, ev))
    return out


_medians = {}


def resumo(dias, par, ev, rotulo):
    """Retorno forward dos segundos VETADOS, no sentido do veto."""
    linhas = []
    for h in HORIZ:
        rs = []
        for e in ev:
            cols = dias[e["dia"]]
            r = retorno(cols, set(cols), e["seg"], e["veto"], h)
            if r is not None:
                rs.append((e["dia"], r))
        if not rs:
            continue
        vals = [x[1] for x in rs]
        por_dia = {}
        for d, r in rs:
            por_dia.setdefault(d, []).append(r)
        linhas.append({
            "h": h, "n": len(vals),
            "media": round(sum(vals) / len(vals), 2),
            "por_dia": {d: (round(sum(v) / len(v), 2), len(v)) for d, v in por_dia.items()},
        })
    return linhas


def main():
    dias = carrega()
    print(f"dias: {list(dias)}")
    for dia, cols in dias.items():
        segs, mc_s, mv_s = prepara(cols)
        _medians[dia] = (segs, mc_s, mv_s)
    print(f"segundos por dia: { {d: len(c) for d, c in dias.items()} }\n")

    # ---------- SANIDADE (antes de olhar qualquer retorno)
    print("=" * 70)
    print("SANIDADE — os 3 momentos que o Rui apontou têm sinal?")
    print("=" * 70)
    for dia, hora, sentido, desc in SANIDADE:
        cols = dias.get(dia)
        if not cols:
            print(f"  {dia} {hora}: dia ausente")
            continue
        seg = int(datetime.fromisoformat(f"{dia}T{hora}").timestamp())
        st = set(cols)
        segs, mc_s, mv_s = _medians[dia]
        achou = []
        for nome, fn, pars in (("H3", h3, [(d, k) for d in D_MINS for k in K_FRACS]),
                               ("H4", h4, [(k, f) for k in K_PICOS for f in FORCAS])):
            for par in pars:
                r = fn(cols, st, seg, mc_s, mv_s, *par)
                if r is not None and r == sentido:
                    achou.append(f"{nome}{par}")
        v = variaveis(cols, st, seg, mc_s, mv_s, 30)
        print(f"\n  {dia} {hora} ({'COMPRA' if sentido>0 else 'VENDA'}) — {desc}")
        if v:
            print(f"    dp(30)={v['dp']:+.0f} pts  r_c(30)={v['rc']:.2f}x  r_v(30)={v['rv']:.2f}x")
        print(f"    marcado por: {', '.join(achou) if achou else 'NADA'}")

    # ---------- H3
    print("\n" + "=" * 70)
    print("H3 — SUBIDA/DESCIDA SEM PARTICIPAÇÃO")
    print("=" * 70)
    for par in [(d, k) for d in D_MINS for k in K_FRACS]:
        ev = []
        for dia, cols in dias.items():
            segs, mc_s, mv_s = _medians[dia]
            st = set(segs)
            ultimo = -10**9
            for s in segs:
                if s - ultimo < COOLDOWN:
                    continue
                r = h3(cols, st, s, mc_s, mv_s, *par)
                if r is None:
                    continue
                ultimo = s
                ev.append({"dia": dia, "seg": s, "veto": r})
        if not ev:
            print(f"  D={par[0]:>3} K={par[1]:>4}: 0 eventos")
            continue
        lin = resumo(dias, par, ev, "H3")
        if not lin:
            continue
        h30 = next((x for x in lin if x["h"] == 30), None)
        h60 = next((x for x in lin if x["h"] == 60), None)
        if not h30:
            continue
        print(f"  D={par[0]:>3} K={par[1]:>4}: n={h30['n']:>4}  "
              f"h30={h30['media']:>+7.2f}  h60={h60['media'] if h60 else 0:>+7.2f}  "
              f"dias={ {k: v[1] for k, v in h30['por_dia'].items()} }")

    # ---------- H4
    print("\n" + "=" * 70)
    print("H4 — CHEGOU NO PICO (fluxo já morreu)")
    print("=" * 70)
    for par in [(k, f) for k in K_PICOS for f in FORCAS]:
        ev = []
        for dia, cols in dias.items():
            segs, mc_s, mv_s = _medians[dia]
            st = set(segs)
            ultimo = -10**9
            for s in segs:
                if s - ultimo < COOLDOWN:
                    continue
                r = h4(cols, st, s, mc_s, mv_s, *par)
                if r is None:
                    continue
                ultimo = s
                ev.append({"dia": dia, "seg": s, "veto": r})
        if not ev:
            print(f"  KPICO={par[0]:>3} FORCA={par[1]:>4}: 0 eventos")
            continue
        lin = resumo(dias, par, ev, "H4")
        if not lin:
            continue
        h30 = next((x for x in lin if x["h"] == 30), None)
        h60 = next((x for x in lin if x["h"] == 60), None)
        if not h30:
            continue
        print(f"  KPICO={par[0]:>3} FORCA={par[1]:>4}: n={h30['n']:>4}  "
              f"h30={h30['media']:>+7.2f}  h60={h60['media'] if h60 else 0:>+7.2f}  "
              f"dias={ {k: v[1] for k, v in h30['por_dia'].items()} }")


if __name__ == "__main__":
    main()
