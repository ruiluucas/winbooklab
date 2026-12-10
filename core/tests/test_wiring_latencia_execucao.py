from __future__ import annotations

import pytest

from winbookcore.infra.config import Config
from winbookcore.infra.wiring import montar

LATENCIA_MINIMA_MS = 100

def _config(tmp_path) -> Config:
    return Config(WBL_INTENCOES=str(tmp_path / "intencoes.json"),
                  WBL_WS_HOST="127.0.0.1")

def test_o_wiring_cria_a_sessao_com_latencia_de_execucao(tmp_path):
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
