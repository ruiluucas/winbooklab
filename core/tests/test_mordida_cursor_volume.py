from __future__ import annotations

import os
import sys
from collections import defaultdict

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))

from winbookcore.dominio.cursor_fita import (  # noqa: E402
    I_FLAGS, I_LAST, I_MS, I_TIME, I_VOL_REAL, CursorFita,
)

class CursorAntigo:

    def __init__(self):
        self.ultimo_msc = 0
        self.ultimo_time_s = 0
        self._vistos: dict[int, dict[tuple, int]] = {}
        self.total = 0

    def novos(self, lote, agora_ns=None):      # noqa: ARG002 — ignorado de propósito
        if not lote:
            return []
        ordenado = sorted(lote, key=lambda t: int(t[I_MS]))
        consumido = (self._vistos.get(self.ultimo_msc, {})
                     if self.ultimo_msc else {})
        contador: dict[tuple, int] = defaultdict(int)
        saida = []
        for t in ordenado:
            msc = int(t[I_MS])
            if msc < self.ultimo_msc:
                continue
            if msc == self.ultimo_msc:
                assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]),
                              int(t[I_FLAGS]))
                vistos = consumido.get(assinatura, 0)
                contador[assinatura] += 1
                if contador[assinatura] <= vistos:
                    continue
                saida.append(t)
                continue
            saida.append(t)
        if not saida:
            return []
        novo_msc = max(int(t[I_MS]) for t in saida)
        novo_time = max(int(t[I_TIME]) for t in saida)
        ocor: dict[int, dict[tuple, int]] = {}
        for t in ordenado:
            msc = int(t[I_MS])
            if msc != novo_msc:
                continue
            assinatura = (msc, float(t[I_LAST]), float(t[I_VOL_REAL]),
                          int(t[I_FLAGS]))
            ocor.setdefault(msc, {})
            ocor[msc][assinatura] = ocor[msc].get(assinatura, 0) + 1
        self._vistos = ocor
        self.ultimo_msc = novo_msc
        self.ultimo_time_s = max(self.ultimo_time_s, novo_time)
        self.total += len(saida)
        return saida

T0 = 1_763_600_000
P0 = 10_000_000_000
PASSO_POLL = 50_000_000

def _t(msc: int, last: float = 170_000.0, vol: float = 1.0) -> tuple:
    return (T0, last - 5.0, last, last, vol, msc, 32, vol)

import inspect

_ESPERADO = "(self, lote, *, agora_ns"
_assinatura = str(inspect.signature(CursorFita.novos))
if _ESPERADO not in _assinatura:
    raise ImportError(
        f"`CursorFita.novos` não tem o desambiguador de 07/12 ({_assinatura}). "
        f"Os testes deste arquivo comparam o código ANTIGO com o NOVO — rodar "
        f"contra uma versão sem `agora_ns` não prova nada.")

def _polls(cls, lotes):
    cur = cls()
    aceitos = []
    for k, lote in enumerate(lotes):
        aceitos.extend(list(cls._aceita(cur, lote, P0 + k * PASSO_POLL)))
    return aceitos

def _aceita_novo(self, lote, agora_ns):
    return self.novos(lote, agora_ns=agora_ns)

CursorFita._aceita = _aceita_novo

def _aceita_antigo(self, lote, agora_ns):   # noqa: ARG001 — ignora de propósito
    return self.novos(lote)

CursorAntigo._aceita = _aceita_antigo

def test_rajada_represada_no_SEGUNDO_inteiro_perde_o_ultimo_ms():
    p1 = [_t(1000, 170_000), _t(1001, 170_005)]
    p2 = p1 + [_t(1001, 170_010)]
    lotes = [p1, p2]

    antigo = _polls(CursorAntigo, lotes)
    novo = _polls(CursorFita, lotes)

    assert len(antigo) == 3, f"o código antigo deveria aceitar os 3: {len(antigo)}"
    assert len(novo) == 3, f"o código novo aceitou {len(novo)}, esperado 3"
    assert len(novo) == len(antigo), "o código novo não pode REGREDIR aqui"

def test_cursor_descarta_ms_ANTERIOR_por_DECISAO():
    p1 = [_t(1000, 170_000), _t(1001, 170_005)]
    p2 = [_t(1000, 170_000), _t(1001, 170_005), _t(1002, 170_010)]
    p3 = [_t(1000, 170_000), _t(1001, 170_005), _t(1002, 170_010),
          _t(1000, 170_002)]
    lotes = [p1, p2, p3]

    novo = _polls(CursorFita, lotes)

    assert len(novo) == 3, (
        f"o cursor aceitou {len(novo)}; a decisão é descartar o atrasado em ms "
        f"fechado e manter 3. Se este número mudou, a troca re-entrega por "
        f"atrasado foi refeita — leia o docstring antes de aceitar.")

def test_reentrega_nao_duplica_mes_fechado():
    p1 = [_t(1000, 170_000), _t(1001, 170_005)]
    p2 = p1 + [_t(1002, 170_010)]
    lotes = [p1, p2]

    novo = _polls(CursorFita, lotes)
    assert [t[I_MS] for t in novo] == [1000, 1001, 1002], (
        f"re-entrega duplicou: {[t[I_MS] for t in novo]}. O banco NÃO barra "
        f"isto — `t_recv_ns` e `ts` são regerados a cada poll.")

def test_dois_negocios_identicos_no_mesmo_ms_entram_os_DOIS():
    p = [_t(1000, 170_000, vol=10), _t(1000, 170_000, vol=10)]
    novo = _polls(CursorFita, [p])
    assert len(novo) == 2, f"colapsou idênticos: {len(novo)}"
    assert _polls(CursorFita, [p, p]) == novo + []
    assert len(_polls(CursorFita, [p, p])) == 2

def test_reentrega_idempotente_nao_duplica():
    p = [_t(1000), _t(1001), _t(1002)]
    antigo = _polls(CursorAntigo, [p, p])
    novo = _polls(CursorFita, [p, p])
    assert len(antigo) == 3, f"antigo duplicou: {len(antigo)}"
    assert len(novo) == 3, f"novo duplicou: {len(novo)}"

def test_lote_que_CRESCE_no_ultimo_ms_ordena_certo():
    p1 = [_t(1000, 170_000, 10), _t(1000, 170_005, 5),
          _t(1000, 170_005, 5), _t(1000, 170_010, 3)]
    p2 = p1 + [_t(1000, 170_015, 8), _t(1000, 169_990, 4)]
    novo = _polls(CursorFita, [p1, p2])
    assert len(novo) == 6, f"novo: {len(novo)} (esperado 6)"
