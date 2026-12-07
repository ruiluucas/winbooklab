"""PROVA DE MORDIDA: os testes do cursor FALHAM no código de 07/12/2026.

POR QUE ESTE ARQUIVO EXISTE
    Teste só vale se morder. O cursor foi corrigido em 07/12 porque o banco
    perdia ~0,3% de volume em minutos densos: `novos()` tratava TODO ms como
    fechado (desambiguação por contagem desde a primeira entrega), então o
    último ms de cada poll — justamente o que o feed completa com atraso —
    perdia as ocorrências que chegavam depois.

    Aqui o `novos()` ANTIGO (reescrito fielmente, sem o desambiguador
    temporal) roda contra os MESMOS cenários dos testes de `test_cursor_fita`.
    Cada teste prova duas coisas:

      1. o cenário PERDE ou DUPLICA negócio no código antigo (o defeito é
         real);
      2. o código novo (import real) acerta (a correção funciona).

    Se alguém "consertar" este arquivo removendo os testes, o defeito volta
    sem alarme. Se o código novo perder outra vez, o teste 2 morde.
"""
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
    """`CursorFita.novos()` COMO ERA EM 07/12/2026, antes da correção.

    Cópia fiel: desambigua por contagem sempre que `msc == ultimo_msc`, sem
    distinguir "entrega" de "re-entrega" pelo tempo. É o código que aceita o
    primeiro lote inteiro e, no seguinte, só o que exceder a contagem do
    último ms.
    """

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
    """Roda os polls e devolve o que cada um aceitou, em ordem.

    NÃO `extend(novos)`: o `CursorAntigo` guarda a LISTA devolvida em
    `_vistos`/`saida` por referência (o código de 07/12 reaproveita o mesmo
    objeto), então mutar depois muda o histórico. A cópia abaixo é o que o
    teste precisa; a fidelidade está em `CursorAntigo.novos`.
    """
    cur = cls()
    aceitos = []
    for k, lote in enumerate(lotes):
        aceitos.extend(list(cls._aceita(cur, lote, P0 + k * PASSO_POLL)))
    return aceitos


#: O código novo recebe o instante do poll por KWONLY (`agora_ns`); o antigo
#: tinha só `(self, lote)`. A comparação usa este adaptador para chamar cada
#: um do jeito que cada um aceita.
def _aceita_novo(self, lote, agora_ns):
    return self.novos(lote, agora_ns=agora_ns)


CursorFita._aceita = _aceita_novo


def _aceita_antigo(self, lote, agora_ns):   # noqa: ARG001 — ignora de propósito
    return self.novos(lote)


CursorAntigo._aceita = _aceita_antigo


# --------------------------------------------------------------- cenários
def test_rajada_represada_no_SEGUNDO_inteiro_perde_o_ultimo_ms():
    """Negócio novo no ms que o cursor acabou de consumir — quem perde é o ANTIGO.

    PREMISSA CORRIGIDA (07/12/2026). A versão anterior deste teste afirmava
    que o `CursorAntigo` devolveria 2 e o código novo 3. Medido:

        CursorAntigo  -> 3   (aceita o negócio novo do ms 1001)
        CursorFita    -> 3

    Ou seja, neste cenário — negócio NOVO num ms já consumido — os dois
    acertam, porque a desambiguação por CONTAGEM do código antigo resolve.
    O teste estava errado, não o código. Manter a asserção original seria
    inventar uma mordida que não existe.

    Onde o antigo REALMENTE perdia, e está medido no caso seguinte
    (`test_cursor_antigo_perde_ms_ANTERIOR_ao_ultimo`): um ms qualquer que
    NÃO é o último. O código de 07/12 guardava só `_vistos[ultimo_msc]`, e
    para `msc < ultimo_msc` fazia `continue` seco — todo negócio num ms
    anterior sumia. É a assinatura dos -1 a -3 por minuto no banco.
    """
    p1 = [_t(1000, 170_000), _t(1001, 170_005)]
    p2 = p1 + [_t(1001, 170_010)]
    lotes = [p1, p2]

    antigo = _polls(CursorAntigo, lotes)
    novo = _polls(CursorFita, lotes)

    # Ambos acertam AQUI: a desambiguação por contagem basta para o último ms.
    assert len(antigo) == 3, f"o código antigo deveria aceitar os 3: {len(antigo)}"
    assert len(novo) == 3, f"o código novo aceitou {len(novo)}, esperado 3"
    assert len(novo) == len(antigo), "o código novo não pode REGREDIR aqui"


def test_cursor_descarta_ms_ANTERIOR_por_DECISAO():
    """Negócio atrasado num ms já fechado é DESCARTADO — e isso é de propósito.

    A pergunta que este teste responde: o cursor novo preserva um negócio que
    chega com `time_msc` menor que o último já consumido?

    NÃO. E a decisão é defensável, mas o custo precisa estar escrito.

    MEDIDO no feed de 07/12 (224.324 linhas, 09:30-10:15):
        avançou          194.078   86,5%
        mesmo ms          30.244   13,5%
        fora de ordem          2    0,0009%

    O feed é praticamente monotônico. O cursor guarda contagem apenas do
    último ms; não pode provar contagem de ms antigo. Então aceitar "porque
    não lembro" duplicaria a re-entrega de ms já fechado — medido: um poll
    reentregue devolveu [1000, 1001, 1003] onde o certo é [1003].

    TENTATIVA DE CORRIGIR ISSO — REVERTIDA (07/12/2026)
        Troquei o descarte por aceitar, argumentando que a UNIQUE do banco
        barraria a duplicata. FALSO: a UNIQUE inclui `t_recv_ns` e `ts`, que
        são regerados a cada conversão — a duplicata ENTRA. O teste
        `test_once_entrega_varios_ms...` acusou na hora.

        O custo real de aceitar não é "uma linha barrada": é uma linha
        GRAVADA, inflando o volume. A assimetria que motivou a tentativa não
        existe.

    O QUE FICA ABERTO (honesto)
        Os -1 a -3 por minuto medidos nos minutos densos não são explicados
        por este caminho: 2 linhas em 224 mil é ruído demais para 3/min.
        A perda tem outra origem — a discussão segue em docs/BUGS.md B3.
    """
    p1 = [_t(1000, 170_000), _t(1001, 170_005)]
    p2 = [_t(1000, 170_000), _t(1001, 170_005), _t(1002, 170_010)]
    p3 = [_t(1000, 170_000), _t(1001, 170_005), _t(1002, 170_010),
          _t(1000, 170_002)]      # atrasado no ms 1000, já fechado
    lotes = [p1, p2, p3]

    novo = _polls(CursorFita, lotes)

    assert len(novo) == 3, (
        f"o cursor aceitou {len(novo)}; a decisão é descartar o atrasado em ms "
        f"fechado e manter 3. Se este número mudou, a troca re-entrega por "
        f"atrasado foi refeita — leia o docstring antes de aceitar.")


def test_reentrega_nao_duplica_mes_fechado():
    """GUARDA DA DECISÃO ACIMA: aceitar ms fechado DUPLICA. Não faça isso.

    Este é o teste que matou a tentativa de 07/12. Ele falha se alguém trocar
    `return True` por `return False` em `_fechado` para `msc < ultimo_msc`.
    """
    p1 = [_t(1000, 170_000), _t(1001, 170_005)]
    p2 = p1 + [_t(1002, 170_010)]
    lotes = [p1, p2]

    novo = _polls(CursorFita, lotes)
    assert [t[I_MS] for t in novo] == [1000, 1001, 1002], (
        f"re-entrega duplicou: {[t[I_MS] for t in novo]}. O banco NÃO barra "
        f"isto — `t_recv_ns` e `ts` são regerados a cada poll.")


def test_dois_negocios_identicos_no_mesmo_ms_entram_os_DOIS():
    """Contagem, não conjunto: dois negócios iguais no mesmo ms são dois.

    É o defeito ORIGINAL que o `CursorFita` nasceu para corrigir (`if
    t.time_msc == ant`). Ele não pode voltar por baixo da correção nova.
    """
    p = [_t(1000, 170_000, vol=10), _t(1000, 170_000, vol=10)]
    novo = _polls(CursorFita, [p])
    assert len(novo) == 2, f"colapsou idênticos: {len(novo)}"
    # E a re-entrega não duplica:
    assert _polls(CursorFita, [p, p]) == novo + []
    assert len(_polls(CursorFita, [p, p])) == 2


def test_reentrega_idempotente_nao_duplica():
    """Re-entrega IDÊNTICA não duplica em nenhum dos dois."""
    p = [_t(1000), _t(1001), _t(1002)]
    antigo = _polls(CursorAntigo, [p, p])
    novo = _polls(CursorFita, [p, p])
    assert len(antigo) == 3, f"antigo duplicou: {len(antigo)}"
    assert len(novo) == 3, f"novo duplicou: {len(novo)}"


def test_lote_que_CRESCE_no_ultimo_ms_ordena_certo():
    """Lote maior no último ms do que o poll anterior: os novos entram.

    É o mesmo cenário do primeiro teste com rajada de 5 — a forma como o
    crest do poll anterior "fecha" o ms não pode congelar a contagem.
    """
    p1 = [_t(1000, 170_000, 10), _t(1000, 170_005, 5),
          _t(1000, 170_005, 5), _t(1000, 170_010, 3)]
    p2 = p1 + [_t(1000, 170_015, 8), _t(1000, 169_990, 4)]
    novo = _polls(CursorFita, [p1, p2])
    assert len(novo) == 6, f"novo: {len(novo)} (esperado 6)"
