"""Runner: `python harness/tests/validacao_ruido.py` a partir de research/.

O script e um modulo do pacote `harness`; este wrapper garante que o
diretorio pai (`research/`) esta no sys.path quando executado direto.
"""

import os
import sys

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from harness.tests.validacao_ruido import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
