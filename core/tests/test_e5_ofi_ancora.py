from __future__ import annotations

import inspect
import sys
from pathlib import Path

CORE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(CORE / "python"))

RASTREADOR = CORE / "python/winbookcore/dominio/rastreador.py"

def test_e5_o_ofi_usa_o_ts_do_snapshot():
    fonte = RASTREADOR.read_text()

    assert "ofi.soma(" in fonte, "a chamada de `ofi.soma` sumiu — rever E5"

    i = fonte.find("ofi.soma(")
    trecho = fonte[i:i + 160]

    assert "_ts_ultimo" not in trecho, (
        "o OFI ainda usa `self._ts_ultimo` (carimbo do último TICK) como "
        "âncora. Quando o tick para, a janela de 1 s passa a medir a partir "
        "do último NEGÓCIO, não do instante do livro — e é justamente no "
        "fluxo morto que a exaustão precisa estar certa (achado E5).\n"
        f"trecho: {trecho[:120]}")

def test_e5_ts_ultimo_continua_existindo_para_o_que_ele_serve():
    fonte = RASTREADOR.read_text()
    assert "_ts_ultimo" in fonte, (
        "`_ts_ultimo` foi removido; ela ainda é necessária como marca do "
        "último tick")
    assert fonte.count("_ts_ultimo") >= 2, (
        "`_ts_ultimo` aparece uma vez só: parece ter sido esvaziada em vez "
        "de corrigida")

def test_e5_o_snapshot_tem_ts_proprio():
    from winbookcore.dominio.mercado import Snapshot

    campos = set(getattr(Snapshot, "__dataclass_fields__", {}))
    assert "ts" in campos, (
        f"`Snapshot` não tem `ts`; não há como ancorar o OFI no instante do "
        f"livro. campos: {sorted(campos)}")