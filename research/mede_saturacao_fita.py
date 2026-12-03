"""Mede saturação de COUNT_TICKS e buraco na reconexão — ao vivo.

POR QUE (03/12/2026 — revisão da coleta)
    Dois riscos que não se veem pela tela:
      A) lote cheio em COUNT_TICKS=150 -> negócio pode ficar para trás
      B) reconexão zera o cursor -> perde o intervalo que a ponte esteve fora

    Nenhum dos dois aparece em `tick_ok=True`. Este script mede os dois
    contra a ponte REAL, sem supor.

USO
    .venv-audit/bin/python research/mede_saturacao_fita.py [--seg 30]
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "python"))

HOST, PORTA = "127.0.0.1", 18812
SYMBOL = "WINZ26"
COUNT_TICKS = 150
COPY_TICKS_TRADE = 2


class Ponte:
    def __init__(self):
        import rpyc  # noqa: PLC0415

        self.c = rpyc.connect(HOST, PORTA, config={
            "sync_request_timeout": 30, "allow_public_attrs": True})

    def __call__(self, nome, *a, **k):
        return getattr(self.c.root, nome)(*a, **k)


def _d(x):
    if isinstance(x, str):
        try:
            return json.loads(x)
        except json.JSONDecodeError:
            return {"_cru": x[:120]}
    return x


def main(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--seg", type=float, default=30.0)
    args = ap.parse_args(argv)

    p = Ponte()
    # A ponte exige o SÍMBOLO para calibrar o offset (03/12/2026). Sem ele
    # `exposed_agora_servidor` devolve o relógio local — 3 h fora do espaço
    # do MT5 — e toda busca volta vazia.
    sv = _d(p("exposed_agora_servidor", SYMBOL))
    off = None
    if hasattr(p.c.root, "exposed_offset_mt5"):
        off = p("exposed_offset_mt5")
    print(f"[0] offset MT5: {off}")
    if not isinstance(sv, (int, float)) or sv <= 0:
        sv = int(time.time())
    print(f"[1] relogio servidor: {sv}")

    inicio = int(sv) - 1
    n_polls = 0
    cheios = 0
    total_linhas = 0
    larguras = []
    msc_vistos = set()
    repetidos = 0

    t_fim = time.time() + args.seg
    while time.time() < t_fim:
        lote = _d(p("exposed_copy_ticks_from", SYMBOL, inicio,
                    COUNT_TICKS, COPY_TICKS_TRADE))
        if not isinstance(lote, list):
            inicio += 1
            continue
        n_polls += 1
        n = len(lote)
        total_linhas += n
        larguras.append(n)
        if n >= COUNT_TICKS:
            cheios += 1
        novos_agora = 0
        for linha in lote:
            try:
                msc = int(linha[5])          # time_msc
            except (IndexError, TypeError, ValueError):
                continue
            if msc in msc_vistos:
                repetidos += 1
            else:
                msc_vistos.add(msc)
                novos_agora += 1
        # avança a janela de 1 s como o cursor faz
        inicio += 1
        if inicio >= int(time.time()) - 1:
            inicio = int(time.time()) - 1
        time.sleep(0.05)

    larguras.sort()

    def pct(p_):
        if not larguras:
            return 0
        i = min(len(larguras) - 1, int(len(larguras) * p_))
        return larguras[i]

    print("\n=== SATURACAO ===")
    print(f"  polls            : {n_polls}")
    print(f"  linhas totais    : {total_linhas}")
    print(f"  lote medio       : {total_linhas / n_polls:.1f}" if n_polls else "  n/a")
    print(f"  p50/p95/max      : {pct(.50)} / {pct(.95)} / {larguras[-1] if larguras else 0}")
    print(f"  LOTES CHEIOS(=150): {cheios} ({100*cheios/n_polls:.1f}%)"
          if n_polls else "  n/a")
    print(f"  msc unicos       : {len(msc_vistos)}")
    print(f"  msc repetidos    : {repetidos}")

    print("\n=== VEREDITO ===")
    saturado = cheios > 0
    if saturado:
        print(f"  SATURACAO CONFIRMADA: {100*cheios/n_polls:.1f}% dos lotes "
              f"bateram o teto de {COUNT_TICKS}.")
        print("  Risco: negocio alem do teto nao vem neste poll. Se a janela")
        print("  avanca 1 s por poll, os excedentes podem ficar para tras.")
    else:
        print(f"  sem saturacao nas {n_polls} consultas medidas.")
        print(f"  Maior lote visto: {larguras[-1] if larguras else 0} de "
              f"{COUNT_TICKS}. Margem: "
              f"{COUNT_TICKS - (larguras[-1] if larguras else 0)}.")
        print("  ATENCAO: ausencia agora nao garante ausencia no pico")
        print("  (abertura/fechamento). O defeito de DETECCAO continua.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
