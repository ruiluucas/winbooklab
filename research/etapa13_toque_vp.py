"""etapa13_toque_vp.py — entrada no toque do VP móvel, condicionada a contexto.

PEDIDO DO RUI
    "O preço está respeitando muito essas marcas. Focar só em operações que
     estejam batendo nessas linhas, principalmente no VP. Verificar o andamento
     da média móvel: se está muito inclinada, se o preço está com o volume
     respectivo, e o book de ofertas se está muito cheio naquela região."

O QUE JÁ FOI MEDIDO (antes de escrever filtro)
    - O preço fica só 3-5% do dia a menos de 15 pts do POC; dist média 406-757.
      Ou seja: o toque é evento RARO, não o dia inteiro.
    - 84 toques, retorno h120 a favor do toque: +20,30 pts agregado, acerto 60%.
      MAS por dia: -13,65 / +32,58 / +47,91. O dia 16 inverte.

    O toque puro não sobrevive por dia. Este script testa se CONTEXTO salva.

DEFINIÇÃO CONGELADA (antes de rodar)
    TOQUE: distância ao POC <= 15 pts, vindo de > 40 pts (histerese, para não
    contar a mesma aproximação várias vezes).

    Contexto (todos calculados ATÉ o instante do toque):
      inc20   inclinação da MMA(20s) do mid, pts/s
      inc60   inclinação da MMA(60s), pts/s
      pos5    posição no range dos últimos 5 min (0-1)
      vol_toque  agressão na janela de 5 s / mediana do dia (intensidade)
      book_op  liquidez do lado OPOSTO ao sinal / lado a favor
      em_hvn   o POC vigente está dentro de um HVN do próprio perfil móvel?

    Variantes testadas (TODAS reportadas, nenhuma escolhida):
      V0  toque puro
      V1  toque + inclinação alinhada (inc20 e inc60 com o mesmo sinal do lado)
      V2  V1 + book_op <= 1.0 (o lado oposto NÃO está mais cheio)
      V3  V1 + book_op <= 0.8 (lado oposto mais fino)
      V4  V1 + vol_toque >= 1.5 (agressão acima do normal no toque)

    Horizonte primário: 120 s (onde o efeito agregado foi maior). Secundários:
    60, 180. Custo: 7,6 / 15 / 22,6.

USO
    env -u PYTHONPATH python research/etapa13_toque_vp.py
"""
import bisect
import glob
import json
import os
import statistics
from datetime import datetime

HORIZ = (60, 120, 180)
CUSTOS = (7.6, 15.0, 22.6)
DIST_TOQUE = 15
DIST_RESET = 40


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
        dev = idx.get("perfilDev") or []
        if cols and dev:
            dias[idx["dia"]] = {"cols": cols, "dev": dev}
    return dias


def mediana_cum(cols):
    segs = sorted(cols)
    mc = {}
    ch = []
    atual = 0
    a = None
    for s in segs:
        ch.append(cols[s]["compra"])
        if s - atual >= 60 and len(ch) > 120:
            a = statistics.median(ch)
            atual = s
        mc[s] = a
    return mc


def mma(cols, segs_set, seg, n):
    v = [cols.get(seg - j, {}).get("mid") for j in range(n)]
    v = [x for x in v if x is not None]
    if len(v) < n * 0.7:
        return None
    return sum(v) / len(v)


def coleta(dias):
    eventos = []
    for dia, v in dias.items():
        cols, dev = v["cols"], v["dev"]
        segs = sorted(cols)
        st = set(segs)
        ts_dev = [p["ts"] for p in dev]
        mc = mediana_cum(cols)
        dentro = False
        for seg in segs:
            j = bisect.bisect_right(ts_dev, seg) - 1
            if j < 0:
                continue
            poc = dev[j]["poc"]
            m = cols[seg]["mid"]
            dist = abs(m - poc)
            if dist <= DIST_TOQUE and not dentro:
                dentro = True
                lado = -1 if m > poc else 1     # vem de cima -> vende
                # contexto
                m20, m20a = mma(cols, st, seg, 20), mma(cols, st, seg - 10, 20)
                m60, m60a = mma(cols, st, seg, 60), mma(cols, st, seg - 20, 60)
                if None in (m20, m20a, m60, m60a):
                    continue
                inc20 = (m20 - m20a) / 10
                inc60 = (m60 - m60a) / 20
                jan = [cols.get(seg - k) for k in range(0, 300, 3)]
                ms = [x["mid"] for x in jan if x and x.get("mid") is not None]
                if len(ms) < 30:
                    continue
                lo, hi = min(ms), max(ms)
                pos5 = (m - lo) / (hi - lo) if hi > lo else 0.5
                v5 = [cols.get(seg - k) for k in range(5)]
                v5 = [x for x in v5 if x]
                agr = sum(x["compra"] + x["venda"] for x in v5) / len(v5) if v5 else 0
                mod = mc.get(seg) or 1
                vol_toque = agr / (2 * mod) if mod > 0 else 0
                c = cols[seg]
                bid = sum(x[2] for x in c["celulas"] if x[0] == 2)
                ask = sum(x[2] for x in c["celulas"] if x[0] == 1)
                # lado oposto ao sinal (lado=-1 vende -> oposto é o bid)
                op = bid if lado == -1 else ask
                fa = ask if lado == -1 else bid
                book_op = (op / fa) if fa > 0 else 1.0
                eventos.append({
                    "dia": dia, "seg": seg, "lado": lado, "poc": poc,
                    "inc20": inc20, "inc60": inc60, "pos5": pos5,
                    "vol_toque": vol_toque, "book_op": book_op,
                })
            elif dist > DIST_RESET:
                dentro = False
    return eventos


def retorno(cols, seg, lado, h):
    m0 = cols.get(seg, {}).get("mid")
    m1 = None
    for j in range(6):
        if seg + h - j in cols and cols[seg + h - j].get("mid") is not None:
            m1 = cols[seg + h - j]["mid"]
            break
    if m0 is None or m1 is None:
        return None
    return (m1 - m0) * lado


def filtra(ev, cols, nome):
    if nome == "V0 toque puro":
        return ev
    if nome == "V1 + inclinacao alinhada":
        return [e for e in ev
                if (e["inc20"] * e["lado"] > 0.05 and e["inc60"] * e["lado"] > 0.0)]
    if nome == "V2 + book_op<=1.0":
        return [e for e in ev
                if (e["inc20"] * e["lado"] > 0.05 and e["inc60"] * e["lado"] > 0.0)
                and e["book_op"] <= 1.0]
    if nome == "V3 + book_op<=0.8":
        return [e for e in ev
                if (e["inc20"] * e["lado"] > 0.05 and e["inc60"] * e["lado"] > 0.0)
                and e["book_op"] <= 0.8]
    if nome == "V4 + agressao>=1.5x":
        return [e for e in ev
                if (e["inc20"] * e["lado"] > 0.05 and e["inc60"] * e["lado"] > 0.0)
                and e["vol_toque"] >= 1.5]
    return ev


def main():
    dias = carrega()
    print(f"dias: {list(dias)}")
    ev = coleta(dias)
    print(f"toques detectados: {len(ev)}  { {d: sum(1 for e in ev if e['dia']==d) for d in dias} }\n")

    variantes = ["V0 toque puro", "V1 + inclinacao alinhada", "V2 + book_op<=1.0",
                 "V3 + book_op<=0.8", "V4 + agressao>=1.5x"]
    print(f"{'variante':<26} {'n':>4} " + " ".join(f"{'h'+str(h):>9}" for h in HORIZ))
    print("-" * 76)
    res = {}
    for nome in variantes:
        sel = filtra(ev, None, nome)
        if not sel:
            print(f"{nome:<26}    0")
            continue
        medias = {}
        for h in HORIZ:
            vals = []
            for e in sel:
                r = retorno(dias[e["dia"]]["cols"], e["seg"], e["lado"], h)
                if r is not None:
                    vals.append(r)
            medias[h] = (statistics.mean(vals) if vals else None, len(vals))
        print(f"{nome:<26} {len(sel):>4} " +
              " ".join(f"{medias[h][0]:>+9.2f}" if medias[h][0] is not None else f"{'--':>9}"
                       for h in HORIZ))
        res[nome] = medias

    print("\n=== POR DIA (h=120), variante V1 ===")
    sel = filtra(ev, None, "V1 + inclinacao alinhada")
    for d in sorted(dias):
        vals = []
        for e in sel:
            if e["dia"] != d:
                continue
            r = retorno(dias[d]["cols"], e["seg"], e["lado"], 120)
            if r is not None:
                vals.append(r)
        if vals:
            print(f"  {d}: n={len(vals):>2} media={statistics.mean(vals):>+8.2f} "
                  f"acerto={100*sum(1 for x in vals if x>0)/len(vals):>3.0f}%")

    print("\n=== LIQUIDO h=120 nos 3 cenarios ===")
    for nome, m in res.items():
        b = m.get(120, (None, 0))[0]
        if b is None:
            continue
        print(f"  {nome:<26} bruto {b:>+7.2f} | " +
              " ".join(f"{b-c:>+7.2f}" for c in CUSTOS))


if __name__ == "__main__":
    main()
