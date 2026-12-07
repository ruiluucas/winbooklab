"""DDL: falha que NÃO é idempotência não pode virar INFO (07/12/2026 — P3).

O DEFEITO, MEDIDO
    O boot do core logava, em nível INFO:

        DDL: 5 comando(s) ignorado(s): [21] deadlock detected;
                                       [22] deadlock detected;
                                       [23] deadlock detected

    Com o comentário no código: "tabela/index que já existe em hypertable é
    ruído: só avisa".

    Deadlock NÃO é "já existe". É a transação perdendo a corrida por lock e o
    comando NÃO sendo aplicado. Os comandos 21-23 eram `ADD COLUMN` em
    `book_seg`. Logado como INFO, ninguém viu — e o schema ficou sem as
    colunas que o código pressupõe.

    O mesmo laço de DDL travou o banco por 6 minutos naquele boot (ver P2).

O QUE ESTE TESTE PROVA
    `_classe_falha` separa as três naturezas:
      - `deadlock`            -> erro   (DDL não aplicado, é concorrência)
      - `already exists` / `duplicate` -> ruido (idempotência de verdade)
      - qualquer outra coisa  -> aviso  (falha inesperada, não silencia)
"""
from __future__ import annotations

import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

from winbookcore.banco import _classe_falha  # noqa: E402


def test_deadlock_e_erro_nao_ruido():
    """O caso exato do defeito: deadlock tem que gritar."""
    assert _classe_falha("deadlock detected") == "erro"
    assert _classe_falha("DEADLOCK DETECTED") == "erro"
    assert _classe_falha(
        "canceling statement due to deadlock"
    ) == "erro", "deadlock disfarçado passou como não-erro"


def test_already_exists_continua_sendo_ruido():
    """Contraprova: idempotência de verdade NÃO pode gritar, senão o log
    vira lixo e as pessoas aprendem a ignorar ERROR — que é o que produziu
    o defeito original."""
    assert _classe_falha('relation "tick" already exists') == "ruido"
    assert _classe_falha('duplicate key value violates') == "ruido"


def test_outra_falha_vira_aviso():
    """Falha inesperada não pode ser INFO nem ERROR: precisa aparecer."""
    assert _classe_falha("permission denied for table tick") == "aviso"
    assert _classe_falha("cannot create a unique index without the column ts") == "aviso"
