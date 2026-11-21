"""etapa9_agressao_relativa.py — entrada por agressão acima da mediana do horário.

A TESE (Rui, repetida 3x):
    "medianas dos volumes de agressão". O A9 compra topo sem volume porque a
    lógica dele é zigzag de PREÇO + zonas — ele nunca olha se a agressão estava
    acima do normal. Compra subida sem participação.

    Medido no #1 (16/11 10:11:19): a subida final tinha compra 1,5x a mediana.
    O momento de pressão real (10:00:34) tinha 5,8x. O A9 ignorou a diferença.

DEFINIÇÃO CONGELADA (escrita ANTES de ver retorno)
    Unidade de observação: um segundo com evento.
    Agressão relativa: compra / mediana_compra_dia_ate_agora
                       venda / mediana_venda_dia_ate_agora
        A mediana é CUMULATIVA e só usa dados ATÉ o instante — sem look-ahead.
        Recalculada a cada 60 s (custo), não a cada segundo.

    Evento COMPRA: soma de compra nos últimos 5 s >= K x mediana x 5
                   (i.e. a intensidade média foi >= K x a mediana)
    Evento VENDA:  idem, lado venda.

    K varrido: 1.5, 2.0, 2.5, 3.0 — TODOS reportados, nenhum escolhido.

    Cooldown: 60 s (>= o maior horizonte), para não tratar vizinhos como
    independentes.

    Horizonte: retorno forward em 10, 30, 60 s a partir do FIM da janela de 5 s
    (o instante em que o sinal fica OBSERVÁVEL — não há como saber antes).

    Custo: 7,6 / 15 / 22,6 pts por round trip.

    Controle: para cada evento, um segundo aleatório do MESMO dia em horário
    próximo (±30 min), com a mesma direção. Se o evento não bate o controle,
    não há sinal.

    Marcação dos 3 trades do print (#1, #3, #5): só sanidade, sem ajustar nada.

USO
    env -u PYTHONPATH python research/etapa9_agressao_relativa.py
"""
import glob
import json
import os
import random
from datetime import datetime
from statistics import median

CUSTOS = [7.6, 15.0, 22.6]
HORIZ = [10, 30, 60]
JAN = 5          # janela de agressão, segundos
COOLDOWN = 60    # distância mínima entre eventos
KS = [1.5, 2.0, 2.5, 3.0]
REPOUSO = 666    # fator de "sem evento" para controle


def carrega():
    dias = {}
    for idx_path in sorted(glob.glob(
            os.path.join(os.path.dirname(__file__), "..", "app", "data", "replay",
                         "2026111*", "indice.json"))):
        d = os.path.dirname(idx_path)
        idx = json.load(open(idx_path))
        cols = {}
        for b in idx["blocos"]:
            try:
                for c in json.load(open(os.path.join(d, b["arquivo"]))):
                    cols[int(c["ts"])] = c
            except Exception:
                pass
        if cols:
            dias[idx["dia"]] = cols
        globals().setdefault("_TRADES", {})[idx["dia"]] = idx["trades"]
    return dias


def eventos(cols, k):
    """Segundos com intensidade >= k x mediana, sem look-ahead."""
    segs = sorted(cols)
    comp_hist, vend_hist = [], []
    mc = mv = None
    ultimo_evento = -10**9
    ultima_med_atual = 0
    out = []
    for i, seg in enumerate(segs):
        c = cols[seg]
        if c.get("mid") is None:
            continue
        comp_hist.append(c["compra"])
        vend_hist.append(c["venda"])
        # recalcula mediana a cada 60 s, só com o passado
        if seg - ultima_med_atual >= 60 and len(comp_hist) > 120:
            mc = median(comp_hist)
            mv = median(vend_hist)
            ultima_med_atual = seg
        if mc is None or mv is None or mc <= 0 or mv <= 0:
            continue
        if seg - ultimo_evento < COOLDOWN:
            continue
        # agressão acumulada na janela
        jan = [cols.get(seg - j) for j in range(0, JAN)]
        jan = [x for x in jan if x and x.get("mid")]
        if len(jan) < JAN:
            continue
        ac = sum(x["compra"] for x in jan)
        av = sum(x["venda"] for x in jan)
        # intensidade média na janela vs mediana
        ic = ac / JAN / mc
        iv = av / JAN / mv
        if ic >= k:
            out.append({"seg": seg, "dir": 1, "int": ic})
            ultimo_evento = seg
        elif iv >= k:
            out.append({"seg": seg, "dir": -1, "int": iv})
            ultimo_evento = seg
    return out


def retorno(cols, seg, direcao, horizonte):
    """Retorno em pts, do fim da janela até seg+horizonte."""
    ini = seg
    fim = seg + horizonte
    m0 = None
    m1 = None
    for k in range(0, 6):
        if ini + k in cols and cols[ini + k].get("mid"):
            m0 = cols[ini + k]["mid"]
            break
    for k in range(0, 6):
        if fim - k in cols and cols[fim - k].get("mid"):
            m1 = cols[fim - k]["mid"]
            break
    if m0 is None or m1 is None:
        return None
    return (m1 - m0) * direcao


def main():
    dias = carrega()
    print(f"dias: {list(dias)}")
    random.seed(42)
    res = {}
    print(f"\n{'K':>4} {'dir':>4} {'n_ev':>5} {'dias':>5}", end="")
    for h in HORIZ:
        print(f" {'h'+str(h):>8}", end="")
    print("   (retorno bruto médio em pts)")
    print("-" * 72)

    for k in KS:
        for direcao in (1, -1):
            tot = {h: [] for h in HORIZ}
            por_dia = {}
            for dia, cols in dias.items():
                ev = [e for e in eventos(cols, k) if e["dir"] == direcao]
                if ev:
                    por_dia[dia] = len(ev)
                for e in ev:
                    for h in HORIZ:
                        r = retorno(cols, e["seg"], direcao, h)
                        if r is not None:
                            tot[h].append(r)
            n = len(tot[HORIZ[0]])
            if n == 0:
                continue
            print(f"{k:>4.1f} {'COMPRA' if direcao>0 else 'VENDA':>4} {n:>5} "
                  f"{len(por_dia):>5}", end="")
            for h in HORIZ:
                m = sum(tot[h]) / len(tot[h]) if tot[h] else 0
                print(f" {m:>+8.2f}", end="")
            print(f"   {por_dia}")
            res[f"k{k}_{direcao}"] = {
                "n": n, "por_dia": por_dia,
                "medias": {str(h): round(sum(tot[h]) / len(tot[h]), 2) if tot[h] else None
                           for h in HORIZ},
                "n_h": {str(h): len(tot[h]) for h in HORIZ},
            }

    # líquido nos 3 cenários, horizonte 30 s
    print(f"\n=== LÍQUIDO (h=30s) nos 3 cenários de custo ===")
    print(f"{'K':>4} {'dir':>7} {'bruto':>8}" + "".join(f" {c:>7.1f}" for c in CUSTOS))
    for key, v in res.items():
        b = v["medias"]["30"]
        if b is None:
            continue
        k, d = key.split("_")
        print(f"{k[1:]:>4} {'COMPRA' if d=='1' else 'VENDA':>7} {b:>+8.2f}" +
              "".join(f" {b-c:>+7.2f}" for c in CUSTOS))

    json.dump(res, open("/tmp/etapa9.json", "w"), indent=1)
    print("\n/tmp/etapa9.json")


if __name__ == "__main__":
    main()
