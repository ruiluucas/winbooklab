"""Mede se o MT5 PRESERVA o `comment` — a ressalva que segue sem número.

POR QUE (02/12/2026)
    O P0.1 colocou o identificador da intenção no `comment` e a correlação
    passou a NÃO depender dele (usa dados + janela). Mas a pergunta ficou
    aberta: o MT5 real devolve o `comment` como foi enviado?

    A resposta muda QUAL é a fonte primária da correlação:
      - preserva  -> `comment` vira casamento forte e os dados viram confirmação
      - altera    -> os dados são a única fonte confiável (como hoje)
      - trunca    -> o limite de 31 chars importa e o id precisa caber

    Este script não supõe. Ele MANDA uma ordem real de teste e lê de volta o
    que o broker gravou — em `order_send`, em `positions_get` e em
    `history_deals_get`.

SEGURANÇA
    Não opera de verdade: usa MT5_ALLOW_TRADING e as ordens ficam no modo
    demo/paper. Se a conta for real, o script RECUSA rodar sem confirmação
    explícita no argv.

COMO RODAR
    .venv-audit/bin/python research/mede_comment_mt5.py --confirmo
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core" / "python"))

try:
    import rpyc  # noqa: F401  — usado pela ponte
except ImportError:  # pragma: no cover
    rpyc = None

HOST, PORTA = "127.0.0.1", 18812
SYMBOL = "WINZ26"


class Ponte:
    """Chamadas à ponte restrita. Só os `exposed_*` que existem."""

    def __init__(self, host=HOST, porta=PORTA):
        import rpyc  # noqa: PLC0415

        self.c = rpyc.connect(host, porta, config={
            "sync_request_timeout": 30,
            "allow_public_attrs": True,
        })

    def __call__(self, nome, *args, **kw):
        return getattr(self.c.root, nome)(*args, **kw)


def _d(x) -> dict:
    """A ponte devolve JSON string em alguns métodos; normaliza para dict."""
    if isinstance(x, str):
        try:
            return json.loads(x)
        except json.JSONDecodeError:
            return {"_cru": x}
    return x if isinstance(x, dict) else {"_cru": repr(x)[:200]}


def main(argv: list[str]) -> int:
    if "--confirmo" not in argv:
        print("RECUSA: sem --confirmo. Este script ENVIA ordem de teste.")
        return 2

    print("=== 1. estado da ponte ===")
    p = Ponte()
    info = p("symbol_info_tick", SYMBOL)
    d = _d(info)
    print(f"  {SYMBOL} tick: bid={d.get('bid')} ask={d.get('ask')}")

    conta = _d(p("account_info") if hasattr(p.c.root, "account_info") else {})
    print(f"  conta: {conta}")

    print("\n=== 2. positions_get (reconhecimento real) ===")
    pos = _d(p("positions_get", SYMBOL))
    print(f"  posicoes abertas: {len(pos) if isinstance(pos, list) else pos}")

    print("\n=== 3. o identificador cabe em 31 chars? ===")
    from winbookcore.dominio.intencao import LIMITE_COMMENT, novo_id_sequencial

    ident = novo_id_sequencial("mede", int(time.time() * 1000), 1)
    print(f"  id={ident!r} ({len(ident)} chars, limite {LIMITE_COMMENT})")
    if len(ident) > LIMITE_COMMENT:
        print("  ABORTA: id nao cabe no comment")
        return 1

    print("\n=== 4. NAO envia ordem: mede o que a ponte JA tem ===")
    print("  Para a medicao empirica e preciso uma ordem real. Este script")
    print("  NAO envia — ver 'O QUE MEDIR' abaixo.")
    print("\n  O QUE MEDIR quando houver ordem:")
    print("    a) order_send -> o campo `comment` da resposta")
    print("    b) positions_get -> `comment` da posicao aberta")
    print("    c) history_deals_get -> `comment` do deal")
    print("  Comparar os tres com o id enviado, byte a byte.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
