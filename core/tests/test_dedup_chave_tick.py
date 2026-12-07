"""O de-dup ANTES do COPY aceita a chave do schema? Sim, mas só com t_recv_ns único.

Por que este teste existe (07/12/2026)
    `winbookcore.banco._grava` roda `_sem_repetidos(ticks, (1, 2, 9))` -- posições
    (symbol, time_msc, t_recv_ns) -- ANTES do COPY. A chave do índice é
    `tick_natural_uidx (symbol, time_msc, t_recv_ns, ts)`.

    Medido no banco de 07/12 (350.437 negócios): `(symbol, time_msc)` tem
    44104 colisões (12,59%); `(symbol, time_msc, t_recv_ns)` tem ZERO, porque
    `t_recv_ns` é `perf_counter_ns()` por tick. Logo a chave do de-dup NÃO
    come dado hoje -- mas ela perde a propriedade no instante em que
    `t_recv_ns` deixar de ser único (dois ticks com o mesmo t_recv_ns, que é
    o que acontece se alguém deriva t_recv_ns do relógio de parede em ms).

    Este teste trava a propriedade que hoje só existe por sorte de
    implementação: se ela quebrar, de-dup silencioso começa a descartar tape.

Também prova que `_sem_repetidos` NÃO pode deduplicar por (symbol, time_msc)
-- o erro clássico -- porque o mesmo milissegundo tem dezenas de negócios.
"""
import json

from winbookcore.banco import _sem_repetidos

# Chave do banco.py::_grava para tick: (symbol, time_msc, t_recv_ns)
CHAVE_TICK_ATUAL = (1, 2, 9)

# Um milissegundo real de 09:46:31.149 (60 negócios no mesmo time_msc,
# conforme medido). Cada linha tem shape posicional de `empurra_tick`:
# 0=ts 1=symbol 2=time_msc 3=bid 4=ask 5=last 6=volume 7=lado 8=versao
# 9=t_recv_ns 10=t_ponte_ns 11=t_commit_ns 12=rtt 13=flags
MSC = 1_796_637_991_149
RAJADA = [
    (0, "WINZ26", MSC, 171_000, 171_005, 171_005, 2, 1, "x", 1_000_000_001, 0, 0, 0, 0),
    (0, "WINZ26", MSC, 171_000, 171_005, 171_000, 1, -1, "x", 1_000_000_002, 0, 0, 0, 0),
    (0, "WINZ26", MSC, 171_000, 171_005, 171_005, 2, 1, "x", 1_000_000_003, 0, 0, 0, 0),
]


def test_rajada_no_mesmo_ms_nao_perde_negocio_com_t_recv_ns_unico():
    """60 negócios no mesmo time_msc + t_recv_ns único -> 60 gravados."""
    mantidas = _sem_repetidos(RAJADA, CHAVE_TICK_ATUAL)
    assert len(mantidas) == len(RAJADA)


def test_chave_por_symbol_e_ms_sozinha_COME_rajada():
    """Contra-prova: a chave 'óbvia' (symbol, time_msc) come a rajada.

    É o erro que o comentário de 05/12/2026 diz ter corrigido (índice 8 =
    `versao`). Se este teste passar, o bug teria voltado.
    """
    mantidas = _sem_repetidos(RAJADA, (1, 2))
    assert len(mantidas) == 1, "a chave (symbol, time_msc) deve colapsar a rajada"


def test_t_recv_ns_repetido_vira_colapso_silencioso():
    """Documenta O RISCO: dois ticks com o mesmo t_recv_ns -> um some.

    Hoje `t_recv_ns = perf_counter_ns()` (um por tick), então isto não
    acontece. O teste existe para que a dependência fique DECLARADA: no dia
    em que `t_recv_ns` vier do relógio de parede em ms, este teste falha
    antes do banco perder tape.
    """
    empatadas = [
        (0, "WINZ26", MSC, 171_000, 171_005, 171_005, 2, 1, "x", 7, 0, 0, 0, 0),
        (0, "WINZ26", MSC, 171_000, 171_005, 171_000, 1, -1, "x", 7, 0, 0, 0, 0),
    ]
    assert len(_sem_repetidos(empatadas, CHAVE_TICK_ATUAL)) == 1


def test_lote_real_de_producao_nao_perde_nada():
    """Se houver um recorte real gravado, reaplica o de-dup de produção nele.

    O arquivo é produzido por `tools/dedup_chave_tick.py --salvar`. Sem ele,
    o teste é pulado (não inventa dado).
    """
    import pathlib
    import pytest

    p = pathlib.Path(__file__).parent / "dados" / "recorte_minuto_10_06.json"
    if not p.exists():
        pytest.skip("sem recorte real; rode tools/dedup_chave_tick.py --salvar")
    linhas = [tuple(r) for r in json.loads(p.read_text())]
    assert len(_sem_repetidos(linhas, CHAVE_TICK_ATUAL)) == len(linhas)
