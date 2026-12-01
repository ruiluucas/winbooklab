"""Por que a exaustão disparou ZERO vezes em 416 mil ticks?

O gatilho tem quatro condições em série:
    1. dist_zona <= TOLERANCIA_ZONA (15 pts)
    2. agressao_antes > 0
    3. agora <= agressao_antes * QUEDA_AGRESSAO_EXAUSTAO (0.5)
    4. lado coerente com OFI

Este script conta quantas vezes cada uma reprova, para saber onde o funil
fecha. Sem isso, "0 eventos" é indistinguível de "regra impossível".
"""
from __future__ import annotations

import os
import sys
from collections import Counter
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ.parent / "core" / "python"))
sys.path.insert(0, str(RAIZ))

from winbookcore.dominio.microestrutura import (  # noqa: E402
    QUEDA_AGRESSAO_EXAUSTAO, TOLERANCIA_ZONA, LeituraFluxo, distancia_zonas,
    exaustao,
)
from winbookcore.dominio.parametros import JANELA_AGRESSAO  # noqa: E402
from exaustao_serie_nova import (  # noqa: E402
    _book_no_ms, carrega, zonas_progressivas,
)


def main() -> int:
    dia = sys.argv[1] if len(sys.argv) > 1 else "2026-12-01"
    ticks, book = carrega(dia)
    print(f"{dia}: {len(ticks)} ticks\n")

    funil = Counter()
    dists = []
    agora_ratio = []

    fluxo: list[tuple] = []
    vol_compra = vol_venda = 0.0
    agressao_antes = 0.0
    ultimo_seg = -1
    ultimo_proc = 0

    for i, t in enumerate(ticks):
        fluxo.append((t["t"], t["vol"] if t["lado"] > 0 else 0.0,
                      t["vol"] if t["lado"] < 0 else 0.0, t["last"]))
        corte = t["t"] - JANELA_AGRESSAO
        # Base da exaustao = o volume que ocupava a janela ANTES de expirar.
        # So muda quando algo expira — igual ao `_expira_fluxo` do rastreador.
        # Setar isto a cada passo (como eu fiz na 1a versao) forca razao ~1,00
        # e o gatilho nunca dispara: foi o erro que produziu "0 eventos".
        # A base do rastreador e `_vol_janela` ANTES de remover os expirados
        # (rastreador.py:180). Capturar depois do pop faz base == agora e a
        # razao fica travada em 1,00 — foi o erro do meu 1o diagnostico.
        if fluxo and fluxo[0][0] < corte:
            agressao_antes = max(0.0, vol_compra) + max(0.0, vol_venda)
        while fluxo and fluxo[0][0] < corte:
            _, _vc_a, _vv_a, _ = fluxo.pop(0)
            vol_compra -= _vc_a
            vol_venda -= _vv_a
        if t["lado"] > 0:
            vol_compra += t["vol"]
        elif t["lado"] < 0:
            vol_venda += t["vol"]

        seg = int(t["t"])
        if seg == ultimo_seg:
            continue
        ultimo_seg = seg
        if i - ultimo_proc < 20:
            continue
        ultimo_proc = i

        funil["avaliacoes"] += 1

        zonas = zonas_progressivas(ticks, i)
        if not zonas:
            funil["sem_zona"] += 1
            continue
        d = distancia_zonas(t["last"], zonas)
        if d == float("inf"):
            funil["zona_infinita"] += 1
            continue
        dists.append(d)
        if d > TOLERANCIA_ZONA:
            funil["reprova_dist"] += 1
            continue
        funil["passa_dist"] += 1

        agora = max(0.0, vol_compra) + max(0.0, vol_venda)
        if agressao_antes <= 0:
            funil["reprova_base_zero"] += 1
            continue
        funil["passa_base"] += 1
        r = agora / agressao_antes
        agora_ratio.append(r)
        if agora > agressao_antes * QUEDA_AGRESSAO_EXAUSTAO:
            funil["reprova_queda"] += 1
            continue
        funil["passa_queda"] += 1

        j = _book_no_ms(book, int(t["t"] * 1000))
        q_bid = q_ask = 0.0
        if j:
            for lado, _n, _p, vol in j:
                if lado == 2:
                    q_bid += vol
                elif lado == 1:
                    q_ask += vol
        leitura = LeituraFluxo(
            vol_compra=max(0.0, vol_compra), vol_venda=max(0.0, vol_venda),
            preco_ini=fluxo[0][3] if fluxo else t["last"],
            preco_fim=t["last"], q_bid=q_bid, q_bid_antes=q_bid,
            q_ask=q_ask, q_ask_antes=q_ask, ofi_1s=0.0,
        )
        s = exaustao(leitura, d, agressao_antes)
        if s:
            funil["DISPAROU"] += 1
        else:
            funil["reprova_lado_ou_ofi"] += 1

    print("FUNIL (cada avaliacao passa ou reprova na primeira condicao):")
    for k in ("avaliacoes", "sem_zona", "zona_infinita", "reprova_dist",
              "passa_dist", "reprova_base_zero", "passa_base",
              "reprova_queda", "passa_queda", "reprova_lado_ou_ofi",
              "DISPAROU"):
        v = funil.get(k, 0)
        tot = funil["avaliacoes"] or 1
        print(f"  {k:24} {v:8d}  {100*v/tot:6.1f}%")

    if dists:
        dists.sort()
        n = len(dists)
        print(f"\ndist_zona: p10={dists[n//10]:.1f} p50={dists[n//2]:.1f} "
              f"p90={dists[9*n//10]:.1f} (tol={TOLERANCIA_ZONA})")
    if agora_ratio:
        agora_ratio.sort()
        n = len(agora_ratio)
        print(f"razao agora/antes: p10={agora_ratio[n//10]:.2f} "
              f"p50={agora_ratio[n//2]:.2f} p90={agora_ratio[9*n//10]:.2f} "
              f"(precisa <= {QUEDA_AGRESSAO_EXAUSTAO})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
