from __future__ import annotations

import asyncio
import json
import os
import sys

HOST = os.getenv("WBL_HEALTH_HOST", "127.0.0.1")
PORTA = int(os.getenv("WBL_HEALTH_PORTA", os.getenv("WBL_WS_PORT", "8765")))
LEITURA_S = float(os.getenv("WBL_HEALTH_LEITURA_S", "5"))
IDADE_MAX_S = float(os.getenv("WBL_HEALTH_IDADE_MAX_S", "10"))

async def _um_frame() -> dict | None:
    from winbookcore.cliente_ws import pedir

    bruto = await pedir(f"ws://{HOST}:{PORTA}", None, timeout_s=LEITURA_S)
    if bruto is None:
        return None
    msg = json.loads(bruto)
    if msg.get("tipo") != "estado":
        return None
    return msg.get("dados") or {}

def avaliar(dados: dict) -> tuple[bool, str]:
    coleta = dados.get("coleta") or {}
    stats = dados.get("stats") or {}
    idade_t = coleta.get("idade_tick_s")
    idade_b = coleta.get("idade_book_s")
    if idade_t is None:
        idade_t = stats.get("idade_tick_s")
    if idade_b is None:
        idade_b = stats.get("idade_book_s")
    tick_ok = coleta.get("tick_ok", stats.get("tick_ok", True))
    book_ok = coleta.get("book_ok", stats.get("book_ok", True))

    if idade_t is None and idade_b is None:
        return False, "nenhum tick nem book recebido desde o boot"
    if idade_t is None:
        return False, "tick nunca chegou"
    if idade_b is None:
        return False, "book nunca chegou"

    pior = max(float(idade_t), float(idade_b))
    if pior > IDADE_MAX_S:
        qual = "tick" if float(idade_t) >= float(idade_b) else "book"
        return False, (f"{qual} sem atualizar há {pior:.0f}s "
                       f"(limite {IDADE_MAX_S:.0f}s)")

    if not tick_ok:
        return False, f"core marcou tick_ok=false (idade {idade_t}s)"
    if not book_ok:
        return False, f"core marcou book_ok=false (idade {idade_b}s)"

    return True, f"tick {float(idade_t):.1f}s, book {float(idade_b):.1f}s"

def main() -> int:
    try:
        dados = asyncio.run(_um_frame())
    except Exception as e:  # noqa: BLE001 — health nunca estoura, sempre responde
        print(f"sem resposta do core em ws://{HOST}:{PORTA}: "
              f"{type(e).__name__}: {str(e)[:120]}")
        return 2

    if dados is None:
        print("conectou mas o primeiro frame não é de estado")
        return 2

    ok, motivo = avaliar(dados)
    print(motivo)
    return 0 if ok else 1

if __name__ == "__main__":
    sys.exit(main())
