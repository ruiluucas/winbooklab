from __future__ import annotations

"""Ledger append-only dos trials: research/trials/<agente>.csv.

- IDs prefixados por agente: A-001, A-002, ..., B-001, ...
- IDs sao sequenciais e UNICOS: o harness le o CSV antes de anexar;
  o proximo ID e max(indice existente)+1 (nunca reusa).
- Toda linha tem 22 colunas fixas (CAMPOS). O harness grava e o
  orquestrador une em `research/trials_global.csv` (mesmas colunas +
  coluna `agente`). Nao editado: apenas append.
"""

import csv
import os

from . import util

CAMPOS = [
    "id",              # A-001 ...
    "agente",          # A | B | C | D
    "fase",            # fase1 (default)
    "hipotese",        # A1, A2, ... B3, C4, D2
    "ts_utc",          # ISO 8601 do momento do append
    "horizonte",       # 5|15|30|60
    "custo",           # 2.5 | 7.5
    "n_eventos",
    "n_dias",
    "dias_positivos",  # x/y
    "ic_spearman",
    "bruto_mean",
    "liq_passivo_mean",
    "liq_ativo_mean",
    "t_cluster",
    "p_wild",
    "p1",              # TRUE/FALSE
    "p2",              # TRUE/FALSE
    "passou",          # P1 e P2
    "lds",             # log-likelihood ou 0.0 (vazio = n/d)
    "descricao",       # texto livre sem quebra de linha
    "seed",
]

_GLOBAL_CAMPOS = ["agente", "fase", "id"] + [c for c in CAMPOS if c not in ("agente", "id", "fase")]


def caminho(agente):
    ag = str(agente).strip().upper()[:1]
    if ag not in util.AGENTES:
        raise ValueError(f"agente invalido: {agente!r} (use A, B, C ou D)")
    return os.path.join(util.TRIALS, f"{ag}.csv")


def le(agente):
    """Linhas do ledger do agente (lista de dicts); [] se nao existe."""
    p = caminho(agente)
    if not os.path.exists(p):
        return []
    with open(p, newline="") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def n_trials(agente):
    """Trials ja gravados no ledger do agente."""
    return len(le(agente))


def _proximo_id(agente, linhas):
    ag = str(agente).strip().upper()[:1]
    mx = 0
    for r in linhas:
        rid = str(r.get("id", ""))
        if rid.startswith(ag + "-"):
            try:
                mx = max(mx, int(rid.split("-", 1)[1]))
            except ValueError:
                pass
    return f"{ag}-{mx + 1:03d}"


def anexa(agente, linha):
    """Anexa uma linha ao ledger do agente; devolve o id gerado."""
    ag = str(agente).strip().upper()[:1]
    if ag not in util.AGENTES:
        raise ValueError(f"agente invalido: {agente!r} (use A, B, C ou D)")
    p = caminho(ag)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    linhas = le(ag)
    novo_id = _proximo_id(ag, linhas)
    row = {"id": novo_id, "agente": ag}
    for k, v in linha.items():
        if k not in ("id", "agente"):
            row[k] = v
    with open(p, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=CAMPOS, extrasaction="ignore")
        if not linhas:
            w.writeheader()
        w.writerow({c: str(row.get(c, "")) if row.get(c, "") is not None else "" for c in CAMPOS})
    return novo_id


def une_global():
    """Une os 4 ledgers em research/trials_global.csv (append-only).

    ID unico global = `<agente>:<id>` (ex.: A:A-001); a coluna `agente` ja
    identifica o prefixo. Nao reescreve linhas existentes.
    """
    os.makedirs(os.path.dirname(util.TRIALS_GLOBAL), exist_ok=True)
    seen = set()
    existe = os.path.exists(util.TRIALS_GLOBAL)
    if existe:
        with open(util.TRIALS_GLOBAL, newline="") as fh:
            for r in csv.DictReader(fh):
                seen.add((r.get("agente", ""), r.get("id", "")))
    linhas = []
    for ag in util.AGENTES:
        for r in le(ag):
            chave = (ag, r.get("id", ""))
            if chave in seen:
                continue
            linhas.append(r)
            seen.add(chave)
    if not linhas:
        return 0
    with open(util.TRIALS_GLOBAL, "a", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=_GLOBAL_CAMPOS, extrasaction="ignore")
        if not existe:
            w.writeheader()
        for r in linhas:
            w.writerow(r)
    return len(linhas)


def reseta_ledger(agente):
    """APENAS TESTE/desenvolvimento: nao usar em producao do agente."""
    p = caminho(agente)
    if os.path.exists(p):
        os.remove(p)
