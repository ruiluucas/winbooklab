"""OfiRolante sem alocação rastreada pelo GC: resultado idêntico, cauda menor.

POR QUE (02/12/2026)
    A versão anterior guardava `(t, valor)` em três deques — uma tupla nova
    por fila por snapshot. Medido com `gc.get_count()`: 3,00 alocações
    RASTREADAS por chamada.

    Tupla é contêiner rastreável: entra na contabilidade do coletor cíclico.
    A cada ~700, uma coleta de geração 0; acumulando, uma de geração 2, que
    percorre TODOS os objetos. O pico de 6 ms da função coincidia com uma
    gen2 (medido: outlier de 9.114 us a 0,027 ms do início da coleta).

    Agora são seis deques pareados (`_t_*` tempo, `_v_*` valor). `float` não
    é rastreado, então o coletor não vê nada. Alocação rastreada: 0,00.

O QUE ESTES TESTES TRAVAM
    1. EQUIVALÊNCIA. Compara contra a implementação antiga (tuplas) em
       book aleatório — incluindo lado único e profundidades variadas.
       Sem isso, a otimização seria troca de velocidade por resultado
       diferente, que é o pior negócio possível.
    2. PAREAMENTO. `_t_*` e `_v_*` têm sempre o mesmo tamanho. Se um lado
       sair do outro, `_fatia` casaria tempo de um snapshot com valor de
       outro — erro silencioso e perigoso.
    3. ZERA. Limpa os SEIS deques; esquecer um lado quebra o pareamento
       acima.
    4. ALOCAÇÃO. Confirma que a redução existe (não regride para tuplas).
"""
from __future__ import annotations

import gc
import random
import sys
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "python"))

from winbookcore.dominio.mercado import Lado, Snapshot  # noqa: E402
from winbookcore.dominio.microestrutura import (  # noqa: E402
    OfiRolante,
    ofi,
    profundidade_l1,
    recomposicao_passiva,
    utilizavel,
)


class _Antigo:
    """Implementação anterior, com tuplas. Mantida AQUI como referência —
    é a única forma honesta de provar equivalência."""

    def __init__(self, janelas, guarda_s=None):
        self.janelas = tuple(float(j) for j in janelas)
        self._guarda_s = float(guarda_s if guarda_s is not None
                               else max(self.janelas))
        self._fila: deque = deque()
        self._prof: deque = deque()
        self._rec: deque = deque()
        self._anterior = None

    def empurra(self, snap, ts=None):
        if not utilizavel(snap):
            return 0.0
        passo = ofi(self._anterior, snap)
        rec = recomposicao_passiva(self._anterior, snap)
        prof = profundidade_l1(snap)
        self._anterior = snap
        t = float(ts if ts is not None else snap.ts.timestamp())
        self._fila.append((t, passo))
        self._prof.append((t, prof))
        self._rec.append((t, rec))
        corte = t - self._guarda_s
        for fila in (self._fila, self._prof, self._rec):
            while fila and fila[0][0] < corte:
                fila.popleft()
        return passo

    def _fatia(self, fila, janela_s, agora):
        if not fila:
            return []
        t = float(agora if agora is not None else fila[-1][0])
        return [v for ts, v in fila if ts >= t - float(janela_s)]

    def soma(self, janela_s, agora=None):
        return sum(self._fatia(self._fila, janela_s, agora))

    def recomposicao(self, janela_s=1.0, agora=None):
        return sum(self._fatia(self._rec, janela_s, agora))

    def profundidade_media(self, janela_s=1.0, agora=None):
        vals = self._fatia(self._prof, janela_s, agora)
        pos = [v for v in vals if v > 0]
        return sum(pos) / len(pos) if pos else 0.0


def _snap_aleatorio(rng: random.Random, i: int) -> Snapshot:
    """Book com profundidade e lado variáveis — o caso que pega divergência.

    Um book fixo de 5x5 não exercita as ramificações de `ofi` (bid que sobe,
    desce, empata) nem o lado único do leilão.
    """
    n = rng.choice([1, 3, 5, 10])
    bid0 = 178000.0 + rng.randint(-30, 30)
    ladder = [(Lado.BID, bid0 - 5 * k, rng.randint(1, 500)) for k in range(n)]
    if rng.random() > 0.05:      # 5% de lado único
        ladder += [(Lado.ASK, bid0 + 5 + 5 * k, rng.randint(1, 500))
                   for k in range(n)]
    return Snapshot(ts=datetime.now(timezone.utc), t_recv_ns=i, bid=bid0,
                    ask=bid0 + 5.0, ladder=tuple(ladder))


def test_equivale_a_implementacao_antiga():
    """Nove saídas comparadas em 2.000 snapshots aleatórios."""
    rng = random.Random(42)
    novo = OfiRolante()
    velho = _Antigo(novo.janelas, novo._guarda_s)
    for i in range(2_000):
        snap = _snap_aleatorio(rng, i)
        ts = i * 0.1
        assert novo.empurra(snap, ts) == velho.empurra(snap, ts), (
            f"OFI do passo divergiu no snapshot {i}")
        for janela in (1.0, 5.0, 10.0):
            assert novo.soma(janela, ts) == pytest.approx(velho.soma(janela, ts))
            assert novo.recomposicao(janela, ts) == pytest.approx(
                velho.recomposicao(janela, ts))
            assert novo.profundidade_media(janela, ts) == pytest.approx(
                velho.profundidade_media(janela, ts))


def test_deques_pareados_tem_sempre_o_mesmo_tamanho():
    """`_t_*` e `_v_*` não podem desalinhar — é o custo do desenho."""
    rng = random.Random(7)
    m = OfiRolante()
    for i in range(500):
        m.empurra(_snap_aleatorio(rng, i), ts=i * 0.05)
        assert len(m._t_fila) == len(m._v_fila)
        assert len(m._t_prof) == len(m._v_prof)
        assert len(m._t_rec) == len(m._v_rec)


def test_zera_limpa_os_seis_deques():
    m = OfiRolante()
    rng = random.Random(3)
    for i in range(20):
        m.empurra(_snap_aleatorio(rng, i), ts=i * 0.1)
    m.zera()
    for d in (m._t_fila, m._v_fila, m._t_prof, m._v_prof, m._t_rec, m._v_rec):
        assert len(d) == 0
    assert m._anterior is None


def test_nao_aloca_objetos_rastreados_por_chamada():
    """A razão da mudança: o coletor cíclico não deve ver nada por snapshot.

    Se alguém reintroduzir a tupla `(t, v)`, este teste falha — que é o
    objetivo. Não basta `p50` estar bom; é a alocação que dispara a gen2.
    """
    rng = random.Random(11)
    m = OfiRolante()
    snaps = [_snap_aleatorio(rng, i) for i in range(64)]
    for s in snaps[:10]:
        m.empurra(s)

    gc.collect()
    gc.disable()                 # mede só a contabilidade, sem coletor
    try:
        antes = gc.get_count()[0]
        for i in range(5_000):
            m.empurra(snaps[i % 64], ts=i * 0.01)
        alocadas = gc.get_count()[0] - antes
    finally:
        gc.enable()

    por_chamada = alocadas / 5_000
    assert por_chamada < 0.5, (
        f"{por_chamada:.2f} alocações rastreadas por chamada — a tupla por "
        f"fila voltou? (antes da otimização era 3,00)")
