"""etapa8_filtro_book.py — o book no instante da entrada separa os trades bons?

PERGUNTA
    Os dois trades examinados à mão mostram coisas opostas:
      #1 (16/11 10:11:19) COMPRA — o ask (venda disponível) quase dobrou
         enquanto o preço subia (1.014 -> 1.389 -> 2.067) e o volume comprador
         CAÍA (17 -> 8). Parede de oferta crescendo; subida sem fluxo.
      #3 (16/11 10:11:59) COMPRA — compra 13 x venda 2 no segundo, 35 x 6 no
         seguinte, ask secando (1.006 -> 937). Fluxo comprador de verdade.

    Se essa diferença for sistemática, um filtro na ENTRADA separa os dois.

O QUE MEDE (sem look-ahead — só o que existe ATÉ o segundo da entrada)
    Para cada trade, no segundo da entrada e nos 3 anteriores:
      d_delta     delta (compra-venda) médio nos últimos 3 s
      d_imb       variação da liquidez do lado OPOSTO: ask no segundo da
                  entrada / média dos 3 s anteriores - 1  (posição comprada ->
                  lado oposto é o ask). >0 significa parede crescendo CONTRA.
      d_imb_pro   variação da liquidez do lado A FAVOR (bid para compra).
      vol_3s      volume executado nos 3 s anteriores
      mid_3s      variação do mid nos 3 s anteriores (entrada perseguindo?)

    Nada aqui consulta o futuro. Todas as variáveis existem antes da decisão.

SAÍDA
    Tabela por trade e, no fim, separação: quanto cada variável discrimina entre
    trades que deram lucro e trades que deram prejuízo.

USO
    env -u PYTHONPATH python research/etapa8_filtro_book.py
"""
import glob
import json
import os
import statistics
from datetime import datetime


def carrega():
    dias = {}
    for idx_path in sorted(glob.glob(
            os.path.join(os.path.dirname(__file__), "..", "app", "data", "replay",
                         "2026111*", "indice.json"))):
        dia_dir = os.path.dirname(idx_path)
        idx = json.load(open(idx_path))
        cols = {}
        for b in idx["blocos"]:
            try:
                for c in json.load(open(os.path.join(dia_dir, b["arquivo"]))):
                    cols[int(c["ts"])] = c
            except Exception:
                pass
        trades = [t for t in idx["trades"] if t.get("reancorado")]
        dias[idx["dia"]] = {"cols": cols, "trades": trades}
    return dias


def lado_vol(col, lado):
    return sum(x[2] for x in col["celulas"] if x[0] == lado)


def features(cols, seg, direcao):
    """Tudo calculado com dado ATÉ `seg`. Retorna None se faltar base."""
    ante = [cols.get(seg - k) for k in (1, 2, 3)]
    ante = [c for c in ante if c and c.get("mid")]
    atual = cols.get(seg)
    if not atual or not atual.get("mid") or len(ante) < 2:
        return None

    d_med = statistics.mean([c["compra"] - c["venda"] for c in ante])
    # lado oposto à posição: comprado -> ask(1); vendido -> bid(2)
    lado_op = 1 if direcao > 0 else 2
    lado_fa = 2 if direcao > 0 else 1
    op_ant = statistics.mean([lado_vol(c, lado_op) for c in ante])
    fa_ant = statistics.mean([lado_vol(c, lado_fa) for c in ante])
    op_agr = lado_vol(atual, lado_op)
    fa_agr = lado_vol(atual, lado_fa)

    return {
        "d_delta": d_med,
        "d_imb": (op_agr / op_ant - 1) if op_ant > 0 else 0.0,
        "d_imb_pro": (fa_agr / fa_ant - 1) if fa_ant > 0 else 0.0,
        "vol_3s": statistics.mean([c["compra"] + c["venda"] for c in ante]),
        "mid_3s": (atual["mid"] - ante[-1]["mid"]) * (1 if direcao > 0 else -1),
    }


def main():
    dias = carrega()
    linhas = []
    for dia, v in dias.items():
        for t in v["trades"]:
            seg = int(datetime.fromisoformat(t["ts_entrada"]).timestamp())
            f = features(v["cols"], seg, t["direcao"])
            if f is None:
                continue
            linhas.append({"dia": dia, "n": t["ordem_na_sessao"],
                           "dir": t["direcao"], "pts": t["pontos_liquidos"], **f})

    print(f"trades com features calculáveis: {len(linhas)}\n")
    print(f"{'dia':>6} {'#':>3} {'dir':>4} {'pts':>8} {'d_delta':>8} "
          f"{'d_imb':>8} {'d_imb_pro':>10} {'vol_3s':>7} {'mid_3s':>7}")
    print("-" * 76)
    for r in linhas:
        print(f"{r['dia'][-2:]:>6} {r['n']:>3} {r['dir']:>4} {r['pts']:>+8.1f} "
              f"{r['d_delta']:>+8.1f} {r['d_imb']:>+8.1%} {r['d_imb_pro']:>+10.1%} "
              f"{r['vol_3s']:>7.0f} {r['mid_3s']:>+7.1f}")

    bons = [r for r in linhas if r["pts"] > 0]
    ruins = [r for r in linhas if r["pts"] <= 0]
    print(f"\n=== separação (lucro {len(bons)} x prejuízo {len(ruins)}) ===")
    for var, nome in (("d_delta", "delta médio 3s"),
                      ("d_imb", "variação lado OPOSTO"),
                      ("d_imb_pro", "variação lado A FAVOR"),
                      ("vol_3s", "volume 3s"),
                      ("mid_3s", "mid andou 3s a favor")):
        b = [r[var] for r in bons]
        m = [r[var] for r in ruins]
        print(f"{nome:<24} lucro={statistics.mean(b):>+8.2f}  "
              f"prejuízo={statistics.mean(m):>+8.2f}  "
              f"dif={statistics.mean(b)-statistics.mean(m):>+8.2f}")

    json.dump(linhas, open("/tmp/etapa8.json", "w"), indent=1)
    print("\n/tmp/etapa8.json")


if __name__ == "__main__":
    main()
