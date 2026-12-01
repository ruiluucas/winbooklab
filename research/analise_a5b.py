"""A5b — Resposta de fluxo. ENTRANDO DEPOIS DA CONFIRMAÇÃO.

O BUG QUE ESTE ARQUIVO CORRIGE (auditoria 02/12/2026, achado #5)
    A versão anterior media `mov(i) = mid(w_i + 20s) - mid(w_i)` e rotulava a
    janela `i` olhando a janela `i+1`:

        t        t+10       t+20       t+30
        |---------|----------|----------|
        janela i   janela i+1
        ZERO       |
                   ^ o padrão C->V só é conhecido AQUI (t+20)

    O retorno terminava exatamente no instante em que o sinal ficava
    conhecido. Não sobrava pregão para operar: look-ahead de 100% do
    horizonte medido.

    MEDIDO na série de 01/12 (mesmo dia, mesmo dado):

        no sinal        C->V -47,4   V->C +56,4
        pós-confirmação C->V  +2,1   V->C  +5,5

    O "alpha" inteiro era o look-ahead. O resultado anterior está RETRATADO.

O QUE ESTE SCRIPT FAZ AGORA
    1. O sinal só existe quando a janela seguinte confirma (fim de `i+1`).
    2. A entrada é no primeiro preço APÓS essa confirmação (início de `i+2`).
    3. A saída é `--horizonte` segundos depois DA ENTRADA.
    4. Entrada e saída pagam o toque: compra no ask, vende no bid.
    5. O controle é PAREADO POR HORÁRIO — janelas do mesmo bloco de 30 min.
       Isso é o que a documentação sempre descreveu e o script não fazia:
       aqui usava `g.mov.dropna()`, a média de TODAS as janelas do dia.

Uso:
    python research/analise_a5b.py 2026-12-01
    python research/analise_a5b.py 2026-12-01 --horizonte 20
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
import db  # noqa: E402

#: Janela de classificação da agressão (segundos).
JAN = 10
#: Desbalanceamento mínimo para classificar como ataque.
RAZAO = 1.5
#: Quanto tempo a posição fica aberta, CONTADO A PARTIR DA ENTRADA.
HORIZONTE_S = 20
#: Bloco do controle pareado.
BLOCO_CTRL = "30min"


def janelas(tk: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por janela de `JAN` segundos: volume de cada lado e preços."""
    tk = tk.copy()
    tk["w"] = tk.t.dt.floor(f"{JAN}s")
    g = tk.groupby("w").apply(
        lambda d: pd.Series({
            "compra": d.volume[d.lado_inferido == 1].sum(),
            "venda": d.volume[d.lado_inferido == -1].sum(),
            "mid": d.mid.iloc[-1],
        }), include_groups=False).reset_index()
    g["razao"] = g.compra / g.venda.replace(0, np.nan)
    g["tipo"] = np.where(g.razao >= RAZAO, "C",
                         np.where(g.razao <= 1 / RAZAO, "V", "N"))
    return g


def _preco_em(snaps, t: pd.Timestamp) -> tuple[float, float] | None:
    """(bid, ask) no primeiro snapshot >= t. None se sair do range."""
    mts = snaps.t.values.astype("datetime64[ns]")
    k = np.searchsorted(mts, np.datetime64(t), side="left")
    if k < 0 or k >= len(mts):
        return None
    r = snaps.iloc[k]
    return float(r.bid), float(r.ask)


def retorno(snaps, t_entrada: pd.Timestamp, seg: int, direcao: int):
    """Retorno EXECUTÁVEL: entra pagando o toque, sai pagando o outro lado.

    `direcao` +1 = comprado (entra no ask, sai no bid);
                 -1 = vendido  (entra no bid, sai no ask).
    """
    e = _preco_em(snaps, t_entrada)
    s = _preco_em(snaps, t_entrada + pd.Timedelta(seconds=seg))
    if e is None or s is None:
        return None
    bid_e, ask_e = e
    bid_s, ask_s = s
    if direcao > 0:
        return bid_s - ask_e
    return bid_e - ask_s


def analisa(dia: str, horizonte: int = HORIZONTE_S) -> dict:
    bk = db.carrega_book(dia)
    tk = db.carrega_tick(dia)
    snaps = db.snaps_do_book(bk)

    mts = snaps.t.values.astype("datetime64[ns]")
    pos = np.clip(
        np.searchsorted(mts, tk.t.values.astype("datetime64[ns]"),
                        side="right") - 1, 0, len(mts) - 1)
    tk["mid"] = snaps.mid.values[pos]

    g = janelas(tk)

    # O sinal da janela i só existe no FIM de i+1 -> entrada no início de i+2.
    eventos = []
    for i in range(len(g) - 2):
        a, b = g.tipo.iloc[i], g.tipo.iloc[i + 1]
        if (a, b) not in (("C", "V"), ("V", "C")):
            continue
        # Opera na direção de QUEM RESPONDEU: C->V (venda respondeu) = short.
        direcao = -1 if (a, b) == ("C", "V") else +1
        t_entrada = g.w.iloc[i + 2]
        r = retorno(snaps, t_entrada, horizonte, direcao)
        if r is None:
            continue
        eventos.append({"seq": f"{a}->{b}", "t": t_entrada,
                        "ret": r, "direcao": direcao})

    if not eventos:
        return {"dia": dia, "n": 0, "por_seq": {}}

    ev = pd.DataFrame(eventos)

    # CONTROLE PAREADO POR HORÁRIO: mesmo bloco de 30 min, mesma direção,
    # mesmo horizonte, em instante aleatório daquele bloco.
    rng = np.random.default_rng(7)
    ctrls = []
    for _, e in ev.iterrows():
        bloco = e.t.floor(BLOCO_CTRL)
        base = g[(g.w >= bloco) & (g.w < bloco + pd.Timedelta(BLOCO_CTRL))]
        if len(base) < 2:
            ctrls.append(np.nan)
            continue
        w = base.w.iloc[int(rng.integers(0, len(base)))]
        ctrls.append(retorno(snaps, w, horizonte, int(e.direcao)))
    ev["ctrl"] = ctrls

    out = {}
    for seq, sub in ev.groupby("seq"):
        s = sub.dropna(subset=["ctrl"])
        if len(s) < 3:
            out[seq] = {"n": len(s), "insuficiente": True}
            continue
        alpha = s.ret - s.ctrl
        out[seq] = {
            "n": len(s),
            "bruto": float(s.ret.mean()),
            "bruto_mediana": float(s.ret.median()),
            "ctrl": float(s.ctrl.mean()),
            "alpha": float(alpha.mean()),
            "alpha_mediana": float(alpha.median()),
            "sd": float(alpha.std()),
        }
    return {"dia": dia, "n": len(ev), "por_seq": out}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("dias", nargs="+")
    ap.add_argument("--horizonte", type=int, default=HORIZONTE_S)
    args = ap.parse_args()

    for dia in args.dias:
        r = analisa(dia, args.horizonte)
        print(f"\n{'=' * 72}")
        print(f"{dia} | {r['n']} eventos | horizonte {args.horizonte}s APÓS a "
              f"confirmação | entrada e saída no toque")
        for seq, d in r["por_seq"].items():
            if d.get("insuficiente"):
                print(f"  {seq}: n={d['n']} (insuficiente)")
                continue
            print(f"  {seq}: n={d['n']:3d} | bruto {d['bruto']:+7.2f} "
                  f"(med {d['bruto_mediana']:+7.2f}) | ctrl {d['ctrl']:+7.2f} "
                  f"| ALPHA {d['alpha']:+7.2f} (med {d['alpha_mediana']:+7.2f})")
    print("\nO retorno acima JÁ pagou o spread (entra e sai no toque).")
    print("Falta descontar emol+corretagem = 5,06 pts do alpha.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
