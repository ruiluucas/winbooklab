"""Roda a validacao em ruido puro do harness.

Uso (da raiz do repo):
  cd research && env -u PYTHONPATH ../.venv/bin/python harness/tests/validacao_ruido.py

Exit 0 = PASSAR (harness nao acusa edge em ruido); exit 1 = FALHAR.
"""

import os
import sys

_RAIZ = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if _RAIZ not in sys.path:
    sys.path.insert(0, _RAIZ)

from harness.tests.validacao_ruido import main  # noqa: E402

if __name__ == "__main__":
    raise SystemExit(main())
