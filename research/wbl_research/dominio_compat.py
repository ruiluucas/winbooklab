"""Camada de compatibilidade do harness com o `core`.

POR QUE ESTA INDIRECAO EXISTE
    O harness de pesquisa NÃO pode importar `winbookcore` pelo caminho normal:
    o `core` roda dentro do container e o `research` roda na máquina de
    pesquisa. Acoplar os dois por `PYTHONPATH` faz o harness depender do
    ambiente do coletor — e um dia o harness "passar" porque importou uma
    versão diferente do A9.

    Aqui o caminho é explícito (variável de ambiente) e o hash da versão
    entra no experimento. Se o caminho não existir, o harness diz isso
    claramente em vez de importar silenciosamente outra coisa.

A ALTERNATIVA REJEITADA
    Copiar o A9 para dentro de `research/`. Duplicar a regra cria duas
    verdades: a pesquisada e a operada. O A9 é a baseline justamente porque
    é o mesmo código que roda em produção — se o harness usasse uma cópia, o
    resultado medido não seria o resultado executável.
"""
from __future__ import annotations

import os
import sys


def _raiz_do_repo() -> str:
    # .../<raiz>/research/wbl_research/dominio_compat.py -> .../<raiz>
    return os.path.dirname(os.path.dirname(os.path.dirname(
        os.path.abspath(__file__))))


def _abre_caminho_core() -> None:
    caminho = os.getenv("WBL_CORE_PATH") or os.path.join(
        _raiz_do_repo(), "core", "python")
    if not os.path.isdir(caminho):
        raise RuntimeError(
            f"core não encontrado em {caminho}. Defina WBL_CORE_PATH ou rode "
            "a partir da raiz do repositório com core/python presente.")
    if caminho not in sys.path:
        sys.path.insert(0, caminho)


_abre_caminho_core()

try:
    from winbookcore.dominio import a9  # noqa: E402
    from winbookcore.dominio.lado import Lado, lado_inferido  # noqa: E402
    from winbookcore.dominio.mercado import Snapshot, Tick  # noqa: E402
    from winbookcore.aplicacao.sessao import SessaoA9  # noqa: E402
    from winbookcore.dominio import parametros  # noqa: E402

    LADO_BID = Lado.BID.value
    LADO_ASK = Lado.ASK.value
    DISPONIVEL = True
    MOTIVO_INDISPONIVEL = None
except Exception as e:  # noqa: BLE001
    LADO_BID, LADO_ASK = 2, 1
    DISPONIVEL = False
    MOTIVO_INDISPONIVEL = f"{type(e).__name__}: {e}"
    a9 = Lado = Snapshot = Tick = SessaoA9 = parametros = None  # type: ignore

    def lado_inferido(last, bid, ask):  # type: ignore
        if last >= ask:
            return 1
        if last <= bid:
            return -1
        return 0


def exigir_core() -> None:
    if not DISPONIVEL:
        raise RuntimeError(
            "o core não pôde ser importado: " + str(MOTIVO_INDISPONIVEL))


__all__ = ["LADO_BID", "LADO_ASK", "a9", "Lado", "Snapshot", "Tick", "SessaoA9",
           "parametros", "lado_inferido", "exigir_core", "DISPONIVEL"]
