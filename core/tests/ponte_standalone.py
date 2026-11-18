"""Sobe a ponte falsa standalone, para testar main.py como processo separado."""
import sys
import time

sys.path.insert(0, "python")
sys.path.insert(0, "tests")

from ponte_falsa import PonteFalsa  # noqa: E402

if __name__ == "__main__":
    porta = int(sys.argv[1]) if len(sys.argv) > 1 else 18814
    p = PonteFalsa(porta=porta, preco=172_000.0).iniciar()
    print(f"ponte falsa em 127.0.0.1:{porta}", flush=True)
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        p.parar()
