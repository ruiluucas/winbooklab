import json

from winbookcore.banco import _sem_repetidos

CHAVE_TICK_ATUAL = (1, 2, 9)

MSC = 1_796_637_991_149
RAJADA = [
    (0, "WINZ26", MSC, 171_000, 171_005, 171_005, 2, 1, "x", 1_000_000_001, 0, 0, 0, 0),
    (0, "WINZ26", MSC, 171_000, 171_005, 171_000, 1, -1, "x", 1_000_000_002, 0, 0, 0, 0),
    (0, "WINZ26", MSC, 171_000, 171_005, 171_005, 2, 1, "x", 1_000_000_003, 0, 0, 0, 0),
]

def test_rajada_no_mesmo_ms_nao_perde_negocio_com_t_recv_ns_unico():
    mantidas = _sem_repetidos(RAJADA, CHAVE_TICK_ATUAL)
    assert len(mantidas) == len(RAJADA)

def test_chave_por_symbol_e_ms_sozinha_COME_rajada():
    mantidas = _sem_repetidos(RAJADA, (1, 2))
    assert len(mantidas) == 1, "a chave (symbol, time_msc) deve colapsar a rajada"

def test_t_recv_ns_repetido_vira_colapso_silencioso():
    empatadas = [
        (0, "WINZ26", MSC, 171_000, 171_005, 171_005, 2, 1, "x", 7, 0, 0, 0, 0),
        (0, "WINZ26", MSC, 171_000, 171_005, 171_000, 1, -1, "x", 7, 0, 0, 0, 0),
    ]
    assert len(_sem_repetidos(empatadas, CHAVE_TICK_ATUAL)) == 1

def test_lote_real_de_producao_nao_perde_nada():
    import pathlib
    import pytest

    p = pathlib.Path(__file__).parent / "dados" / "recorte_minuto_10_06.json"
    if not p.exists():
        pytest.skip("sem recorte real; rode tools/dedup_chave_tick.py --salvar")
    linhas = [tuple(r) for r in json.loads(p.read_text())]
    assert len(_sem_repetidos(linhas, CHAVE_TICK_ATUAL)) == len(linhas)
