"""Caso de uso: montar o snapshot de estado que vai para o app.

RESPONSABILIDADE
    Juntar três fontes num dict com o contrato do WebSocket:
      - o último snapshot do book (mid, bid, ask, ladder);
      - o estado da sessão A9 (zonas, alvo, stop, posição, trades, stats);
      - os contadores de coleta e de arquivo.

O QUE ELE NÃO FAZ
    Não serializa JSON (isso é do adaptador WS), não abre socket, não lê banco.
    Por isso é testável com um dict de retorno de dublês.

INVARIANTE DO CONTRATO (o app quebra se mudar)
    `ts` em SEGUNDOS; `ladder` = [[lado, preco, volume], ...] com bid primeiro;
    `pernadas` é CONTAGEM (int), não a lista; `sigma` é número ou null.
    Ver `app/renderer/nucleo/contrato.js` — ele descarta frame sem `ts`.
"""
from __future__ import annotations

from ..dominio.lado import Lado
from ..dominio.mercado import Snapshot
from ..portas.saidas import Relogio


def _ladder_para_contrato(snap: Snapshot | None) -> list[list]:
    if snap is None:
        return []
    # bid do melhor para o pior, depois ask do melhor para o pior: a mesma
    # leitura de cima para baixo que o bookmap desenha.
    return [[int(lado), preco, vol] for lado, preco, vol in snap.por_lado()]


def montar_estado(snap: Snapshot | None, estado_a9: dict, agressao: tuple[int, int],
                  stats_coleta: dict, stats_arquivo: dict,
                  ciclo_ms: float = 0.0, ciclos: int = 0,
                  relogio: Relogio | None = None) -> dict:
    """Dict completo do contrato. Puro: não toca em I/O."""
    import time
    agora = (relogio or time.time)()

    ts = snap.ts.timestamp() if snap is not None else agora
    mid = snap.mid if snap is not None else None
    bid = snap.bid if snap is not None else None
    ask = snap.ask if snap is not None else None
    spread = (ask - bid) if (bid is not None and ask is not None) else None

    return {
        "ts": ts,
        "mid": mid,
        "bid": bid,
        "ask": ask,
        "spread": spread,
        "ladder": _ladder_para_contrato(snap),
        "zonas": estado_a9["zonas"],
        "pernadas": estado_a9["pernadas"],
        "pernada_mediana": estado_a9.get("pernada_mediana"),
        "alvo": estado_a9["alvo"],
        "stop": estado_a9["stop"],
        "posicao": estado_a9["posicao"],
        "trades": estado_a9["trades"],
        "stats": estado_a9["stats"],
        "sigma": estado_a9["sigma"],
        "ativo": estado_a9["ativo"],
        "modo": estado_a9["modo"],
        "agressao": list(agressao),
        "coleta": stats_coleta,
        "arquivo": stats_arquivo,
        "motor": {"ciclo_ms": round(ciclo_ms, 2), "ciclos": ciclos},
        "erro": estado_a9.get("erro"),
    }


__all__ = ["montar_estado", "Lado"]
