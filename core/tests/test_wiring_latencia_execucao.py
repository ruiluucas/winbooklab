"""O wiring TEM de criar a sessão com latência de execução (08/12/2026).

POR QUE ESTE TESTE EXISTE
    `SessaoA9` aceita `latencia_execucao_ms`, e o default é 0. Com 0,
    `_procura_entrada` chama `_abre(mid, ...)` — a ordem é preenchida no MID,
    que NÃO é preço tocável. Numa venda o book oferece o BID, ~2,5 pts abaixo.

    Medido em 08/12 (venda de 09:46:32):
        book    bid 167.500 / ask 167.505
        entrada 167.497,5   <- 5 pts abaixo do mid, preço que nunca existiu

    O CUSTO (10,06) já contém o spread, então o preenchimento no mid era
    benefício separado e NÃO modelado. Rodando o dia inteiro:
        mid : 68 trades,  -578,3 pts,  -8,50/op, 42,6% acerto
        bid : 65 trades, -1194,0 pts, -18,37/op, 36,9% acerto

MORDIDA PROVADA (08/12/2026)
    Com `test_a9_equivalencia.py` o defeito PASSAVA: ele testa a CLASSE
    `SessaoA9`, não o composition root. Removi `latencia_execucao_ms=100` de
    `wiring.py` e a suíte de equivalência deu "2 passed" — não mordia.

    Este arquivo testa o WIRING. Removendo a latência de `wiring.py` ele falha;
    repondo, passa. É o elo entre a classe correta e o sistema produzido.
"""
from __future__ import annotations

import pytest

from winbookcore.infra.config import Config
from winbookcore.infra.wiring import montar

LATENCIA_MINIMA_MS = 100


def _config(tmp_path) -> Config:
    """`Config` real, apontando o diário de intenções para `tmp_path`."""
    return Config(WBL_INTENCOES=str(tmp_path / "intencoes.json"),
                  WBL_WS_HOST="127.0.0.1")


def test_o_wiring_cria_a_sessao_com_latencia_de_execucao(tmp_path):
    """Sem latência o sistema opera no mid — preço que o book não oferece."""
    app = montar(_config(tmp_path), com_banco=False, com_websocket=False)
    lat = app.sessao.latencia_execucao_ms
    assert lat is not None, (
        "o wiring criou a sessão sem latência: com 0 a ordem preenche no MID, "
        "que não é preço tocável (medido em 08/12: -578,3 pts no mid contra "
        "-1194,0 no bid)")
    assert lat >= LATENCIA_MINIMA_MS, (
        f"latência de {lat} ms no wiring; medido que abaixo de "
        f"{LATENCIA_MINIMA_MS} ms o preenchimento ainda cai no preço do sinal")


def test_a_latencia_do_wiring_e_a_mesma_do_replay(tmp_path):
    """Replay, pesquisa e produção têm de medir o MESMO sistema.

    Se o replay rodar com uma latência e o core com outra, o número do replay
    deixa de valer como previsão do que o sistema faz. O valor do replay é a
    constante `LATENCIA_MS` de `research/gerar_replay_a9.py`.
    """
    import pathlib
    import re

    raiz = pathlib.Path(__file__).resolve().parents[2]
    fonte = (raiz / "research" / "gerar_replay_a9.py").read_text(encoding="utf-8")
    achado = re.search(r"^LATENCIA_MS\s*=\s*(\d+)", fonte, re.MULTILINE)
    assert achado, "LATENCIA_MS sumiu de research/gerar_replay_a9.py"
    lat_replay = int(achado.group(1))

    app = montar(_config(tmp_path), com_banco=False, com_websocket=False)
    assert app.sessao.latencia_execucao_ms == lat_replay, (
        f"wiring usa {app.sessao.latencia_execucao_ms} ms e o replay "
        f"{lat_replay} ms — os números do replay não valem para o core")


if __name__ == "__main__":
    pytest.main([__file__, "-q"])
