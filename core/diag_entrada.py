#!/usr/bin/env python3
"""Diagnóstico: por que a estratégia não entrou (C do pedido de 19/11).

Não grava, não muda nada: só LÊ o push do core e reconstrói, a cada snapshot,
a condição de entrada do A9:

    entrada = mid na BORDA de uma zona E agressão passando do piso E o
              lado dominante >= 1,5x o oposto

Para cada snapshot guarda QUAL critério falhou primeiro, e no fim resume:
quantos snapshots tocaram borda, quantos tiveram agressão suficiente e quantas
vezes os dois coincidiram. É o que distingue "a regra está certa e não havia
oportunidade" de "a regra nunca vê a oportunidade porque o dado não chega".

USO
    python scripts/diag_entrada.py [--segundos 120] [--ws ws://127.0.0.1:8765]

Sai com código 0 sempre: é óleo, não freio.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import time
from collections import Counter

# Mesmos números do A9 (core/python/winbookcore/dominio/parametros.py). Se
# mudarem lá, mude aqui — ou importe de lá: este script roda no host, fora do
# pacote, então repete o valor e o teste `test_diag_entrada_usa_os_mesmos_numeros`
# trava a cópia.
CAMPO = 10                 # pontos de tolerância em torno da borda
AGRESSAO_MIN = 50          # contratos (na prática, NEGÓCIOS — ver agressao)
FATOR_AGRESSAO = 1.5


def avalia(d: dict, janela: list) -> tuple[str, dict]:
    """Classifica o snapshot: 'entraria', 'sem-zona', 'fora-da-borda',
    'agressao-baixa' ou 'lado-insuficiente'. `janela` guarda o melhor falha."""
    mid = d.get("mid")
    zonas = d.get("zonas") or []
    comp, vend = (d.get("agressao") or [0, 0])[:2]
    if mid is None:
        return "sem-mid", {}
    if not zonas:
        return "sem-zona", {}
    borda = None
    for lo, hi in zonas:
        if abs(mid - hi) <= CAMPO:
            borda = ("alta", hi, comp >= vend * FATOR_AGRESSAO)
        elif abs(mid - lo) <= CAMPO:
            borda = ("baixa", lo, vend >= comp * FATOR_AGRESSAO)
        if borda:
            break
    if not borda:
        return "fora-da-borda", {"mid": mid, "comp": comp, "vend": vend}
    if comp + vend < AGRESSAO_MIN:
        return "agressao-baixa", {"borda": borda[0], "comp": comp, "vend": vend}
    if not borda[2]:
        return "lado-insuficiente", {"borda": borda[0], "comp": comp, "vend": vend}
    return "entraria", {"borda": borda[0], "comp": comp, "vend": vend}


async def roda(ws_url: str, segundos: float) -> None:
    # picows (05/12/2026): decisão de arquitetura — uma só pilha de WS no
    # projeto. `websockets.connect` era uma segunda implementação do mesmo
    # protocolo dentro da mesma casa.
    from winbookcore.cliente_ws import transmitir

    contagem = Counter()
    exemplos = {}
    ultima = None
    ativo_antes = None
    bordas_tocadas = 0
    fim = time.time() + segundos
    def _processa(bruto: str) -> None:
        # `nonlocal` porque o laço virou callback: `transmitir` chama esta
        # função a cada frame, e os contadores vivem no escopo de `roda`.
        nonlocal ultima, ativo_antes, bordas_tocadas
        try:
            d = json.loads(bruto).get("dados") or {}
        except (ValueError, AttributeError):
            return
        if d.get("mid") is None:
            return
        classe, info = avalia(d, janela=[])
        contagem[classe] += 1
        if classe in ("fora-da-borda", "sem-zona"):
            if classe not in exemplos:
                exemplos[classe] = info
        elif classe == "entraria":
            bordas_tocadas += 1
            print(f"!! ENTRARIA  mid={d['mid']}  {info}  posicao ja aberta={d.get('posicao')}")
        if classe != ultima:
            print(f"{time.strftime('%H:%M:%S')}  {classe:16s} {info}")
            ultima = classe
        # o que a REGRA fez, para separar "sem oportunidade" de "regra parada"
        ativo_agora = bool(d.get("ativo"))
        if ativo_antes is not None and ativo_agora != ativo_antes:
            print(f"   >> ativo mudou: {ativo_antes} -> {ativo_agora}")
        ativo_antes = ativo_agora

    total = sum(contagem.values()) or 1
    print("\n=== resumo")
    for k, v in contagem.most_common():
        print(f"  {k:16s} {v:5d}  ({100 * v / total:5.1f}%)")
    print(f"  snapshots que ATENDIAM à entrada: {bordas_tocadas}")
    if exemplos:
        print("  amostras de fora-da-borda:", json.dumps(exemplos.get("fora-da-borda"), ensure_ascii=False))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ws", default="ws://127.0.0.1:8765")
    ap.add_argument("--segundos", type=float, default=120.0)
    a = ap.parse_args()
    asyncio.run(roda(a.ws, a.segundos))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
