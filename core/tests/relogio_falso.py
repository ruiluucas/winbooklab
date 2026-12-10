from __future__ import annotations

import threading

class RelogioFalso(threading.Event):

    def __init__(self):
        super().__init__()
        self.esperas: list[float] = []

    def wait(self, timeout=None):  # noqa: D401 — mesma assinatura da stdlib
        if timeout is not None:
            self.esperas.append(float(timeout))
        return self.is_set()

    @property
    def total_esperado(self) -> float:
        return sum(self.esperas)
