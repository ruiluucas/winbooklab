from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.banco import _classe_falha  # noqa: E402

def test_deadlock_e_erro_nao_ruido():
    assert _classe_falha("deadlock detected") == "erro"
    assert _classe_falha("DEADLOCK DETECTED") == "erro"
    assert _classe_falha(
        "canceling statement due to deadlock"
    ) == "erro", "deadlock disfarçado passou como não-erro"

def test_already_exists_continua_sendo_ruido():
    assert _classe_falha('relation "tick" already exists') == "ruido"
    assert _classe_falha('duplicate key value violates') == "ruido"

def test_outra_falha_vira_aviso():
    assert _classe_falha("permission denied for table tick") == "aviso"
    assert _classe_falha("cannot create a unique index without the column ts") == "aviso"
